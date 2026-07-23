from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import (
    SESSION_COOKIE,
    check_login_rate_limit,
    clear_login_failures,
    create_admin_session,
    current_admin,
    hash_password,
    record_login_failure,
    require_csrf,
    require_roles,
    rotate_csrf_token,
    verify_password,
)
from app.config import get_settings
from app.db import get_session
from app.messages.baseline import KEYBOARD_LAYOUTS
from app.models import (
    AdminSession,
    AdminUser,
    AuditLog,
    ContentDraft,
    ContentItem,
    ContentRelease,
    ConversationEvent,
    SystemSetting,
    TelegramUserRestriction,
    now_utc,
)
from app.schemas import (
    AdminCreateRequest,
    AdminUpdateRequest,
    ContentDraftUpdate,
    ContentPreviewRequest,
    ContentPublishRequest,
    LoginRequest,
    RestrictionUpdate,
    SettingsUpdate,
)
from app.secrets import encrypt_secret, secret_hint
from app.services.content import (
    publish_content,
    published_content,
    rollback_content,
    validate_attachments,
    validate_content,
)

router = APIRouter(prefix="/api/admin/v1")


def _trace_id() -> str:
    return uuid.uuid4().hex


def _admin_payload(admin: AdminUser) -> dict:
    return {"id": admin.id, "username": admin.username, "role": admin.role}


def _json_safe(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


async def _audit(
    session: AsyncSession,
    admin: AdminUser,
    action: str,
    object_type: str,
    object_id: str,
    changes: dict,
) -> None:
    session.add(
        AuditLog(
            admin_user_id=admin.id,
            action=action,
            object_type=object_type,
            object_id=object_id,
            changes=_json_safe(changes),
            trace_id=_trace_id(),
        )
    )


@router.post("/auth/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    client_key = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_key)
    admin = await session.scalar(
        select(AdminUser).where(AdminUser.username == payload.username, AdminUser.is_active.is_(True))
    )
    if not admin or not verify_password(admin.password_hash, payload.password):
        record_login_failure(client_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    clear_login_failures(client_key)
    created = await create_admin_session(session, admin)
    response.set_cookie(
        SESSION_COOKIE,
        created.token,
        httponly=True,
        secure=get_settings().admin_cookie_secure,
        samesite="strict",
        max_age=8 * 60 * 60,
    )
    return {"user": _admin_payload(admin), "csrfToken": created.csrf_token, "expiresAt": created.expires_at}


@router.post("/auth/logout")
async def logout(
    request: Request,
    response: Response,
    admin: AdminUser = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
):
    from app.auth import _digest

    token = request.cookies.get(SESSION_COOKIE, "")
    item = await session.scalar(select(AdminSession).where(AdminSession.token_hash == _digest(token)))
    if item:
        await session.delete(item)
    await _audit(session, admin, "auth.logout", "admin_user", str(admin.id), {})
    await session.commit()
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.get("/auth/me")
async def me(admin: AdminUser = Depends(current_admin)):
    return _admin_payload(admin)


@router.post("/auth/csrf")
async def refresh_csrf(
    request: Request,
    admin: AdminUser = Depends(current_admin),
    session: AsyncSession = Depends(get_session),
):
    del admin
    return {"csrfToken": await rotate_csrf_token(request, session)}


@router.get("/admins")
async def list_admins(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    if admin.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient permission")
    rows = list((await session.scalars(select(AdminUser).order_by(AdminUser.username))).all())
    return {
        "items": [
            {
                **_admin_payload(item),
                "isActive": item.is_active,
                "createdAt": item.created_at,
                "lastLoginAt": item.last_login_at,
            }
            for item in rows
        ]
    }


@router.post("/admins")
async def create_admin(
    payload: AdminCreateRequest,
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    if await session.scalar(select(AdminUser).where(AdminUser.username == payload.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "administrator username already exists")
    item = AdminUser(username=payload.username, password_hash=hash_password(payload.password), role=payload.role)
    session.add(item)
    await session.flush()
    await _audit(
        session, admin, "admin.create", "admin_user", str(item.id), {"username": item.username, "role": item.role}
    )
    await session.commit()
    return {**_admin_payload(item), "isActive": item.is_active}


@router.put("/admins/{admin_user_id}")
async def update_admin(
    admin_user_id: int,
    payload: AdminUpdateRequest,
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    item = await session.get(AdminUser, admin_user_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "administrator not found")
    if item.id == admin.id and not payload.is_active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "cannot deactivate the current administrator")
    before = {"role": item.role, "isActive": item.is_active}
    item.role = payload.role
    item.is_active = payload.is_active
    await _audit(
        session,
        admin,
        "admin.update",
        "admin_user",
        str(item.id),
        {"before": before, "after": {"role": item.role, "isActive": item.is_active}},
    )
    await session.commit()
    return {**_admin_payload(item), "isActive": item.is_active}


@router.get("/overview")
async def overview(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    from app.runtime import bot_token_configured

    since = now_utc() - timedelta(hours=24)
    total_users = await session.scalar(select(func.count()).select_from(TelegramUserRestriction)) or 0
    limited = (
        await session.scalar(
            select(func.count())
            .select_from(TelegramUserRestriction)
            .where(TelegramUserRestriction.kind == "limited_until")
        )
        or 0
    )
    conversations = (
        await session.scalar(
            select(func.count()).select_from(ConversationEvent).where(ConversationEvent.created_at >= since)
        )
        or 0
    )
    errors = (
        await session.scalar(
            select(func.count())
            .select_from(ConversationEvent)
            .where(ConversationEvent.created_at >= since, ConversationEvent.result != "sent")
        )
        or 0
    )
    recent_audits = list((await session.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(5))).all())
    runtime_setting = await session.get(SystemSetting, "runtime")
    content = await published_content(session)
    return {
        "users": total_users,
        "limitedUsers": limited,
        "conversationEvents24h": conversations,
        "errors24h": errors,
        "contentVersion": content.version,
        "botConfigured": bot_token_configured(runtime_setting),
        "recentChanges": [
            {
                "action": item.action,
                "objectType": item.object_type,
                "objectId": item.object_id,
                "createdAt": item.created_at,
            }
            for item in recent_audits
        ],
    }


@router.get("/telegram-users")
async def list_users(
    q: str | None = None,
    kind: str | None = None,
    admin: AdminUser = Depends(current_admin),
    session: AsyncSession = Depends(get_session),
):
    del admin
    statement = select(TelegramUserRestriction)
    if q:
        statement = statement.where(
            or_(
                TelegramUserRestriction.display_name.ilike(f"%{q}%"),
                cast(TelegramUserRestriction.telegram_user_id, String).contains(q),
            )
        )
    if kind:
        statement = statement.where(TelegramUserRestriction.kind == kind)
    rows = list((await session.scalars(statement.order_by(TelegramUserRestriction.updated_at.desc()))).all())
    return {"items": [_restriction_payload(item) for item in rows], "total": len(rows)}


@router.get("/telegram-users/{telegram_user_id}")
async def get_user(
    telegram_user_id: int,
    admin: AdminUser = Depends(current_admin),
    session: AsyncSession = Depends(get_session),
):
    del admin
    item = await session.scalar(
        select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == telegram_user_id)
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Telegram user not found")
    return _restriction_payload(item)


def _restriction_payload(item: TelegramUserRestriction) -> dict:
    return {
        "id": item.id,
        "telegramUserId": item.telegram_user_id,
        "displayName": item.display_name,
        "kind": item.kind,
        "limitedUntil": item.limited_until,
        "internalReason": item.internal_reason,
        "version": item.version,
        "updatedAt": item.updated_at,
    }


@router.put("/telegram-users/{telegram_user_id}/restriction")
async def update_restriction(
    telegram_user_id: int,
    payload: RestrictionUpdate,
    admin: AdminUser = Depends(require_roles("operator", "admin")),
    session: AsyncSession = Depends(get_session),
):
    item = await session.scalar(
        select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == telegram_user_id)
    )
    before = _restriction_payload(item) if item else None
    created = item is None
    if created:
        item = TelegramUserRestriction(telegram_user_id=telegram_user_id, kind=payload.kind)
        session.add(item)
    elif payload.version is not None and payload.version != item.version:
        raise HTTPException(status.HTTP_409_CONFLICT, "restriction was updated by another administrator")
    item.kind = payload.kind
    item.display_name = payload.display_name
    item.limited_until = payload.limited_until.astimezone(UTC) if payload.limited_until else None
    item.internal_reason = payload.internal_reason
    item.version = 1 if created else item.version + 1
    item.updated_at = now_utc()
    await session.flush()
    await _audit(
        session,
        admin,
        "restriction.update",
        "telegram_user",
        str(telegram_user_id),
        {"before": before, "after": _restriction_payload(item)},
    )
    await session.commit()
    return _restriction_payload(item)


@router.get("/content")
async def list_content(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    current = await published_content(session)
    items = list((await session.scalars(select(ContentItem).order_by(ContentItem.kind, ContentItem.key))).all())
    drafts = {item.item_id: item for item in (await session.scalars(select(ContentDraft))).all()}
    return {
        "version": current.version,
        "items": [
            {
                "key": item.key,
                "kind": item.kind,
                "text": current.texts[item.key],
                "attachmentPath": current.attachment_paths.get(item.key),
                "referenceText": item.reference_text,
                "evidenceLevel": item.evidence_level,
                "stateScope": item.state_scope,
                "transitionKey": item.transition_key,
                "draftText": drafts[item.id].text if item.id in drafts else current.texts[item.key],
                "draftAttachmentPath": (
                    drafts[item.id].attachment_path if item.id in drafts else current.attachment_paths.get(item.key)
                ),
                "draftRevision": drafts[item.id].revision if item.id in drafts else None,
                "draftBaseVersion": drafts[item.id].base_version if item.id in drafts else current.version,
            }
            for item in items
        ],
        "keyboards": current.keyboards,
    }


@router.get("/content/versions")
async def content_versions(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    rows = list((await session.scalars(select(ContentRelease).order_by(ContentRelease.version.desc()))).all())
    return {
        "items": [
            {
                "version": item.version,
                "status": item.status,
                "publishedAt": item.published_at,
                "rolledBackFrom": item.rolled_back_from,
            }
            for item in rows
        ]
    }


@router.post("/content/versions/{version}/rollback")
async def rollback(
    version: int,
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    try:
        release = await rollback_content(session, version, admin.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    await _audit(session, admin, "content.rollback", "content_release", str(version), {"newVersion": release.version})
    await session.commit()
    return {"version": release.version, "rolledBackFrom": version}


@router.get("/content/{content_key}")
async def get_content_item(
    content_key: str,
    admin: AdminUser = Depends(current_admin),
    session: AsyncSession = Depends(get_session),
):
    del admin
    item = await session.scalar(select(ContentItem).where(ContentItem.key == content_key))
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "content item not found")
    current = await published_content(session)
    draft = await session.get(ContentDraft, item.id)
    return {
        "key": item.key,
        "kind": item.kind,
        "publishedText": current.texts[item.key],
        "publishedAttachmentPath": current.attachment_paths.get(item.key),
        "draftText": draft.text if draft else current.texts[item.key],
        "draftAttachmentPath": draft.attachment_path if draft else current.attachment_paths.get(item.key),
        "draftRevision": draft.revision if draft else None,
        "baseVersion": draft.base_version if draft else current.version,
        "referenceText": item.reference_text,
        "evidenceLevel": item.evidence_level,
        "stateScope": item.state_scope,
        "transitionKey": item.transition_key,
    }


@router.put("/content/{content_key}/draft")
async def save_content_draft(
    content_key: str,
    payload: ContentDraftUpdate,
    admin: AdminUser = Depends(require_roles("operator", "admin")),
    session: AsyncSession = Depends(get_session),
):
    item = await session.scalar(select(ContentItem).where(ContentItem.key == content_key))
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "content item not found")
    current = await published_content(session)
    if payload.base_version != current.version:
        raise HTTPException(status.HTTP_409_CONFLICT, "draft is based on an outdated content version")
    draft = await session.get(ContentDraft, item.id)
    if draft and payload.expected_revision != draft.revision:
        raise HTTPException(status.HTTP_409_CONFLICT, "draft was updated by another administrator")
    candidate = {**current.texts, item.key: payload.text}
    candidate_attachments = {**current.attachment_paths, item.key: payload.attachment_path}
    try:
        validate_content(candidate)
        validate_attachments(candidate_attachments)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    before = {
        "text": draft.text if draft else current.texts[item.key],
        "attachmentPath": draft.attachment_path if draft else current.attachment_paths.get(item.key),
    }
    if draft is None:
        draft = ContentDraft(
            item_id=item.id,
            text=payload.text,
            attachment_path=payload.attachment_path,
            base_version=current.version,
            revision=1,
            updated_by_id=admin.id,
        )
        session.add(draft)
    else:
        draft.text = payload.text
        draft.attachment_path = payload.attachment_path
        draft.revision += 1
        draft.updated_by_id = admin.id
        draft.updated_at = now_utc()
    await _audit(
        session,
        admin,
        "content.draft.update",
        "content_item",
        item.key,
        {
            "before": before,
            "after": {"text": payload.text, "attachmentPath": payload.attachment_path},
            "baseVersion": current.version,
        },
    )
    await session.commit()
    return {
        "key": item.key,
        "draftText": draft.text,
        "draftAttachmentPath": draft.attachment_path,
        "revision": draft.revision,
        "baseVersion": draft.base_version,
    }


@router.post("/content/preview")
async def preview_content(
    payload: ContentPreviewRequest,
    admin: AdminUser = Depends(require_roles("operator", "admin")),
    session: AsyncSession = Depends(get_session),
):
    del admin
    current = await published_content(session)
    unknown = payload.changes.keys() - current.texts.keys()
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"unknown content keys: {sorted(unknown)}")
    texts = {**current.texts, **payload.changes}
    attachment_paths = {**current.attachment_paths, **payload.attachment_paths}
    try:
        validate_content(texts)
        validate_attachments(attachment_paths)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    keyboards = {
        key: [[texts[button_key] for button_key in row] for row in rows] for key, rows in KEYBOARD_LAYOUTS.items()
    }
    return {
        "baseVersion": current.version,
        "texts": texts,
        "attachmentPaths": attachment_paths,
        "keyboards": keyboards,
    }


@router.post("/content/publish")
async def publish(
    payload: ContentPublishRequest,
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    current = await published_content(session)
    if payload.expected_version != current.version:
        raise HTTPException(status.HTTP_409_CONFLICT, "content was published by another administrator")
    unknown = payload.changes.keys() - current.texts.keys()
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"unknown content keys: {sorted(unknown)}")
    unknown_attachments = payload.attachment_paths.keys() - current.attachment_paths.keys()
    if unknown_attachments:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"unknown attachment keys: {sorted(unknown_attachments)}",
        )
    try:
        drafts = list((await session.scalars(select(ContentDraft))).all())
        item_keys = {item.id: item.key for item in (await session.scalars(select(ContentItem))).all()}
        draft_changes = {item_keys[draft.item_id]: draft.text for draft in drafts}
        draft_attachment_changes = {item_keys[draft.item_id]: draft.attachment_path for draft in drafts}
        release = await publish_content(
            session,
            {**draft_changes, **payload.changes},
            attachment_changes={**draft_attachment_changes, **payload.attachment_paths},
            admin_user_id=admin.id,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    await session.execute(ContentDraft.__table__.delete())
    await _audit(
        session,
        admin,
        "content.publish",
        "content_release",
        str(release.version),
        {"keys": sorted(payload.changes), "attachmentKeys": sorted(payload.attachment_paths)},
    )
    await session.commit()
    return {"version": release.version, "effectiveForNewConversations": True}


@router.get("/audit-logs")
async def audit_logs(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    rows = list((await session.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200))).all())
    return {
        "items": [
            {
                "id": item.id,
                "adminUserId": item.admin_user_id,
                "action": item.action,
                "objectType": item.object_type,
                "objectId": item.object_id,
                "changes": item.changes,
                "result": item.result,
                "traceId": item.trace_id,
                "createdAt": item.created_at,
            }
            for item in rows
        ]
    }


@router.get("/conversations")
async def conversations(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    rows = list(
        (
            await session.scalars(select(ConversationEvent).order_by(ConversationEvent.created_at.desc()).limit(200))
        ).all()
    )
    user_ids = {item.telegram_user_id for item in rows}
    users = (
        {
            item.telegram_user_id: item
            for item in (
                await session.scalars(
                    select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id.in_(user_ids))
                )
            ).all()
        }
        if user_ids
        else {}
    )
    groups: dict[int, dict] = {}
    for item in rows:
        group = groups.setdefault(
            item.telegram_user_id,
            {
                "telegramUserId": item.telegram_user_id,
                "displayName": users[item.telegram_user_id].display_name if item.telegram_user_id in users else "",
                "restrictionKind": users[item.telegram_user_id].kind if item.telegram_user_id in users else "unknown",
                "lastActivityAt": item.created_at,
                "eventCount": 0,
                "latestState": item.to_state,
                "latestResult": item.result,
                "events": [],
            },
        )
        group["eventCount"] += 1
        group["events"].append(
            {
                "id": item.id,
                "contentVersion": item.content_version,
                "fromState": item.from_state,
                "inputKey": item.input_key,
                "toState": item.to_state,
                "messageKey": item.message_key,
                "result": item.result,
                "traceId": item.trace_id,
                "createdAt": item.created_at,
            }
        )
    return {"items": list(groups.values())}


@router.get("/parity-matrix")
async def parity_matrix(admin: AdminUser = Depends(current_admin)):
    del admin
    from app.messages.baseline import CONTENTS

    return {"items": [{"key": item.key, "kind": item.kind, "evidenceLevel": item.evidence} for item in CONTENTS]}


async def _settings(session: AsyncSession) -> SystemSetting:
    item = await session.get(SystemSetting, "runtime")
    if item is None:
        item = SystemSetting(
            key="runtime",
            value={
                "botDisplayName": "Unofficial Account Status Assistant",
                "defaultLocale": "en",
                "conversationTtlSeconds": 3600,
            },
        )
        session.add(item)
        await session.commit()
    return item


@router.get("/settings")
async def settings(admin: AdminUser = Depends(current_admin), session: AsyncSession = Depends(get_session)):
    del admin
    item = await _settings(session)
    from app.runtime import bot_token_configured, configured_bot_token

    public_value = {key: value for key, value in item.value.items() if key != "botTokenEncrypted"}
    if bot_token_configured(item) and not public_value.get("botTokenHint"):
        token = await configured_bot_token()
        if token:
            public_value["botTokenHint"] = secret_hint(token)
    return {**public_value, "version": item.version, "botTokenConfigured": bot_token_configured(item)}


@router.put("/settings")
async def update_settings(
    payload: SettingsUpdate,
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    from app.runtime import bot_runtime, bot_token_configured

    item = await _settings(session)
    if item.version != payload.expected_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "settings were updated by another administrator")
    before = dict(item.value)
    encrypted_token = before.get("botTokenEncrypted")
    bot_username = before.get("botUsername")
    token_disabled = before.get("botTokenDisabled", False)
    if payload.bot_token:
        encrypted_token = encrypt_secret(payload.bot_token)
        bot_username = None
        token_disabled = False
    elif payload.clear_bot_token:
        encrypted_token = None
        bot_username = None
        token_disabled = True
    next_value = {
        "botDisplayName": payload.bot_display_name,
        "defaultLocale": payload.default_locale,
        "conversationTtlSeconds": payload.conversation_ttl_seconds,
        "botUsername": bot_username,
        "botTokenDisabled": token_disabled,
        "botTokenHint": secret_hint(payload.bot_token) if payload.bot_token else before.get("botTokenHint"),
    }
    if payload.clear_bot_token:
        next_value.pop("botTokenHint", None)
    if encrypted_token:
        next_value["botTokenEncrypted"] = encrypted_token
    item.value = next_value
    item.version += 1
    item.updated_by_id = admin.id
    item.updated_at = now_utc()
    audit_before = {key: value for key, value in before.items() if key != "botTokenEncrypted"}
    audit_after = {key: value for key, value in item.value.items() if key != "botTokenEncrypted"}
    await _audit(
        session,
        admin,
        "settings.update",
        "system_setting",
        item.key,
        {
            "before": audit_before,
            "after": audit_after,
            "botTokenChanged": bool(payload.bot_token or payload.clear_bot_token),
        },
    )
    await session.commit()
    if payload.clear_bot_token:
        await bot_runtime.stop()
    elif payload.bot_token:
        await bot_runtime.start(payload.bot_token)
    public_value = {key: value for key, value in item.value.items() if key != "botTokenEncrypted"}
    return {
        **public_value,
        "version": item.version,
        "botTokenConfigured": bot_token_configured(item),
        "botRuntimeState": bot_runtime.status.state,
    }


@router.get("/runtime/status")
async def runtime_status(admin: AdminUser = Depends(current_admin)):
    del admin
    from app.runtime import bot_runtime, configured_bot_token

    configured = await configured_bot_token() is not None
    return {
        "api": "running",
        "bot": bot_runtime.status.state if configured else "not_configured",
        "botTokenConfigured": configured,
        "botUsername": bot_runtime.status.username,
        "lastError": bot_runtime.status.last_error,
    }


@router.post("/runtime/reload")
async def runtime_reload(
    admin: AdminUser = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
):
    from app.runtime import bot_runtime

    try:
        started = await bot_runtime.restart_from_settings()
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "stored Bot Token validation failed") from exc
    await _audit(session, admin, "runtime.reload", "runtime", "bot", {"started": started})
    await session.commit()
    return {"accepted": True, "started": started, "state": bot_runtime.status.state}
