from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api import conversations, router
from app.auth import hash_password
from app.db import get_session
from app.models import AdminUser, Base, ConversationEvent, TelegramUserRestriction
from app.services.content import seed_content


@pytest.fixture
async def api_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with factory() as session:
        session.add(AdminUser(username="admin", password_hash=hash_password("test-password"), role="admin"))
        session.add(AdminUser(username="viewer", password_hash=hash_password("viewer-password"), role="viewer"))
        await session.commit()
        await seed_content(session)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = session_override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    await engine.dispose()


async def login(client: AsyncClient, username: str = "admin", password: str = "test-password") -> str:
    response = await client.post("/api/admin/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    assert response.cookies.get("spambot_admin_session")
    return response.json()["csrfToken"]


async def test_conversations_are_grouped_by_telegram_user() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with factory() as session:
        admin = AdminUser(username="reader", password_hash="unused", role="viewer")
        session.add_all(
            [
                admin,
                TelegramUserRestriction(telegram_user_id=99, display_name="Ada", kind="unrestricted"),
                ConversationEvent(
                    telegram_user_id=99,
                    content_version=1,
                    from_state="idle",
                    input_key="/start",
                    to_state="unrestricted",
                    message_key="message.unrestricted",
                    trace_id="a",
                ),
                ConversationEvent(
                    telegram_user_id=99,
                    content_version=1,
                    from_state="unrestricted",
                    input_key="button.unrestricted.thanks",
                    to_state="terminal",
                    message_key="message.thanks",
                    trace_id="b",
                ),
            ]
        )
        await session.commit()
        payload = await conversations(admin, session)
        assert len(payload["items"]) == 1
        group = payload["items"][0]
        assert group["displayName"] == "Ada" and group["eventCount"] == 2
        assert group["latestState"] == "terminal" and len(group["events"]) == 2
    await engine.dispose()


async def test_authentication_csrf_and_roles(api_client: AsyncClient) -> None:
    assert (await api_client.get("/api/admin/v1/auth/me")).status_code == 401
    assert (
        await api_client.post("/api/admin/v1/auth/login", json={"username": "admin", "password": "incorrect"})
    ).status_code == 401
    csrf = await login(api_client)
    assert (await api_client.get("/api/admin/v1/auth/me")).json()["role"] == "admin"
    refreshed = (await api_client.post("/api/admin/v1/auth/csrf")).json()["csrfToken"]
    assert refreshed != csrf
    assert (
        await api_client.post(
            "/api/admin/v1/content/preview",
            headers={"X-CSRF-Token": csrf},
            json={"changes": {}},
        )
    ).status_code == 403
    csrf = refreshed
    assert (await api_client.post("/api/admin/v1/content/preview", json={"changes": {}})).status_code == 403
    accepted = await api_client.post(
        "/api/admin/v1/content/preview",
        headers={"X-CSRF-Token": csrf},
        json={"changes": {"button.recent.yes": "Yes, recently"}},
    )
    assert accepted.status_code == 200
    assert accepted.json()["keyboards"]["keyboard.recent"][0][0] == "Yes, recently"
    await api_client.post("/api/admin/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    viewer_csrf = await login(api_client, "viewer", "viewer-password")
    denied = await api_client.post(
        "/api/admin/v1/content/publish",
        headers={"X-CSRF-Token": viewer_csrf},
        json={"expected_version": 1, "changes": {}},
    )
    assert denied.status_code == 403
    assert (await api_client.get("/api/admin/v1/admins")).status_code == 403


async def test_admin_management_is_admin_only_and_audited(api_client: AsyncClient) -> None:
    headers = {"X-CSRF-Token": await login(api_client)}
    created = await api_client.post(
        "/api/admin/v1/admins",
        headers=headers,
        json={"username": "operator-one", "password": "long-test-password", "role": "operator"},
    )
    assert created.status_code == 200
    assert "password" not in created.json() and created.json()["role"] == "operator"
    duplicate = await api_client.post(
        "/api/admin/v1/admins",
        headers=headers,
        json={"username": "operator-one", "password": "long-test-password", "role": "operator"},
    )
    assert duplicate.status_code == 409
    item_id = created.json()["id"]
    updated = await api_client.put(
        f"/api/admin/v1/admins/{item_id}",
        headers=headers,
        json={"role": "viewer", "is_active": False},
    )
    assert updated.json()["role"] == "viewer" and updated.json()["isActive"] is False
    listing = (await api_client.get("/api/admin/v1/admins")).json()["items"]
    assert any(item["username"] == "operator-one" for item in listing)
    current_id = (await api_client.get("/api/admin/v1/auth/me")).json()["id"]
    self_deactivate = await api_client.put(
        f"/api/admin/v1/admins/{current_id}",
        headers=headers,
        json={"role": "admin", "is_active": False},
    )
    assert self_deactivate.status_code == 422
    audits = (await api_client.get("/api/admin/v1/audit-logs")).json()["items"]
    assert {item["action"] for item in audits} >= {"admin.create", "admin.update"}


async def test_restriction_content_publish_and_rollback(api_client: AsyncClient) -> None:
    headers = {"X-CSRF-Token": await login(api_client)}
    created = await api_client.put(
        "/api/admin/v1/telegram-users/10001/restriction",
        headers=headers,
        json={
            "kind": "limited_until",
            "limited_until": "2026-08-01T12:00:00Z",
            "display_name": "Test User",
            "internal_reason": "fixture",
        },
    )
    assert created.status_code == 200 and created.json()["version"] == 1
    assert (await api_client.get("/api/admin/v1/telegram-users/10001")).json()["kind"] == "limited_until"
    assert (await api_client.get("/api/admin/v1/telegram-users")).json()["total"] == 1
    conflict = await api_client.put(
        "/api/admin/v1/telegram-users/10001/restriction",
        headers=headers,
        json={"kind": "unrestricted", "version": 99},
    )
    assert conflict.status_code == 409
    content = (await api_client.get("/api/admin/v1/content")).json()
    assert (
        next(item for item in content["items"] if item["key"] == "button.limited.why")["transitionKey"]
        == "message.why_reported"
    )
    published = await api_client.post(
        "/api/admin/v1/content/publish",
        headers=headers,
        json={"expected_version": content["version"], "changes": {"message.thanks": "Custom thanks"}},
    )
    assert published.json()["version"] == 2
    item = next(
        item
        for item in (await api_client.get("/api/admin/v1/content")).json()["items"]
        if item["key"] == "message.thanks"
    )
    assert item["text"] == "Custom thanks"
    assert (await api_client.get("/api/admin/v1/content/versions")).json()["items"][0]["version"] == 2
    rolled_back = await api_client.post("/api/admin/v1/content/versions/1/rollback", headers=headers)
    assert rolled_back.json() == {"version": 3, "rolledBackFrom": 1}
    missing = await api_client.post("/api/admin/v1/content/versions/404/rollback", headers=headers)
    assert missing.status_code == 404
    audits = (await api_client.get("/api/admin/v1/audit-logs")).json()["items"]
    assert {item["action"] for item in audits} >= {"restriction.update", "content.publish", "content.rollback"}


async def test_content_validation_and_conflicts(api_client: AsyncClient) -> None:
    headers = {"X-CSRF-Token": await login(api_client)}
    duplicate = await api_client.post(
        "/api/admin/v1/content/preview",
        headers=headers,
        json={"changes": {"button.recent.no": "Yes"}},
    )
    assert duplicate.status_code == 422
    oversized = await api_client.post(
        "/api/admin/v1/content/preview",
        headers=headers,
        json={"changes": {"message.thanks": "x" * 4097}},
    )
    assert oversized.status_code == 422
    unknown = await api_client.post(
        "/api/admin/v1/content/preview", headers=headers, json={"changes": {"unknown": "value"}}
    )
    assert unknown.status_code == 422
    publish_conflict = await api_client.post(
        "/api/admin/v1/content/publish", headers=headers, json={"expected_version": 99, "changes": {}}
    )
    assert publish_conflict.status_code == 409
    publish_unknown = await api_client.post(
        "/api/admin/v1/content/publish",
        headers=headers,
        json={"expected_version": 1, "changes": {"unknown": "value"}},
    )
    assert publish_unknown.status_code == 422
    assert (await api_client.get("/api/admin/v1/content/unknown")).status_code == 404
    assert (
        await api_client.put(
            "/api/admin/v1/content/unknown/draft",
            headers=headers,
            json={"text": "value", "base_version": 1},
        )
    ).status_code == 404


async def test_persistent_content_draft_is_published_and_cleared(api_client: AsyncClient) -> None:
    headers = {"X-CSRF-Token": await login(api_client)}
    assert (await api_client.get("/api/admin/v1/content/message.thanks")).status_code == 200
    draft = await api_client.put(
        "/api/admin/v1/content/message.thanks/draft",
        headers=headers,
        json={"text": "Saved server draft", "attachment_path": ".gitkeep", "base_version": 1},
    )
    assert draft.json()["revision"] == 1
    assert draft.json()["draftAttachmentPath"] == ".gitkeep"
    updated = await api_client.put(
        "/api/admin/v1/content/message.thanks/draft",
        headers=headers,
        json={
            "text": "Updated server draft",
            "attachment_path": ".gitkeep",
            "base_version": 1,
            "expected_revision": 1,
        },
    )
    assert updated.json()["revision"] == 2
    conflict = await api_client.put(
        "/api/admin/v1/content/message.thanks/draft",
        headers=headers,
        json={"text": "Conflict", "base_version": 1, "expected_revision": 1},
    )
    assert conflict.status_code == 409
    stale = await api_client.put(
        "/api/admin/v1/content/message.thanks/draft",
        headers=headers,
        json={"text": "Stale", "base_version": 2, "expected_revision": 2},
    )
    assert stale.status_code == 409
    published = await api_client.post(
        "/api/admin/v1/content/publish", headers=headers, json={"expected_version": 1, "changes": {}}
    )
    assert published.status_code == 200
    detail = (await api_client.get("/api/admin/v1/content/message.thanks")).json()
    assert detail["publishedText"] == "Updated server draft" and detail["draftRevision"] is None
    assert detail["publishedAttachmentPath"] == ".gitkeep"


async def test_attachment_paths_are_validated(api_client: AsyncClient) -> None:
    headers = {"X-CSRF-Token": await login(api_client)}
    content = (await api_client.get("/api/admin/v1/content")).json()
    message = next(item for item in content["items"] if item["key"] == "message.thanks")
    assert message["attachmentPath"] is None and message["draftAttachmentPath"] is None
    unsafe = await api_client.put(
        "/api/admin/v1/content/message.thanks/draft",
        headers=headers,
        json={"text": message["text"], "attachment_path": "../README.md", "base_version": content["version"]},
    )
    assert unsafe.status_code == 422
    button = await api_client.put(
        "/api/admin/v1/content/button.recent.yes/draft",
        headers=headers,
        json={"text": "Yes", "attachment_path": ".gitkeep", "base_version": content["version"]},
    )
    assert button.status_code == 422


async def test_read_resources_settings_runtime_and_logout(api_client: AsyncClient, monkeypatch) -> None:
    token = "123456789:abcdefghijklmnopqrstuvwxyzABCDE"
    started: list[tuple[str, str | None]] = []

    async def start(token: str, username: str | None = None) -> None:
        started.append((token, username))

    async def restart_from_settings() -> bool:
        return True

    monkeypatch.setattr("app.runtime.bot_runtime.start", start)
    monkeypatch.setattr("app.runtime.bot_runtime.restart_from_settings", restart_from_settings)
    headers = {"X-CSRF-Token": await login(api_client)}
    assert (await api_client.get("/api/admin/v1/overview")).status_code == 200
    assert (await api_client.get("/api/admin/v1/conversations")).json() == {"items": []}
    parity = (await api_client.get("/api/admin/v1/parity-matrix")).json()["items"]
    assert any(item["kind"] == "button" for item in parity)
    assert (await api_client.get("/api/admin/v1/telegram-users/404")).status_code == 404
    settings = (await api_client.get("/api/admin/v1/settings")).json()
    updated = await api_client.put(
        "/api/admin/v1/settings",
        headers=headers,
        json={
            "bot_display_name": "Independent Status Assistant",
            "default_locale": "en",
            "conversation_ttl_seconds": 7200,
            "bot_token": token,
            "expected_version": settings["version"],
        },
    )
    assert updated.json()["botDisplayName"] == "Independent Status Assistant"
    assert updated.json()["botTokenConfigured"] is True
    assert updated.json()["botTokenHint"] == "1234••••••••BCDE"
    assert "botToken" not in updated.json() and "botTokenEncrypted" not in updated.json()
    assert token not in str(updated.json())
    assert started == [(token, None)]
    reread = (await api_client.get("/api/admin/v1/settings")).json()
    assert reread["botTokenConfigured"] is True and "botTokenEncrypted" not in reread
    assert reread["botTokenHint"] == "1234••••••••BCDE"
    assert token not in str(reread)
    assert (await api_client.get("/api/admin/v1/overview")).json()["botConfigured"] is True
    conflict = await api_client.put(
        "/api/admin/v1/settings",
        headers=headers,
        json={
            "bot_display_name": "Other",
            "default_locale": "en",
            "conversation_ttl_seconds": 7200,
            "bot_token": None,
            "expected_version": settings["version"],
        },
    )
    assert conflict.status_code == 409
    assert (await api_client.get("/api/admin/v1/runtime/status")).status_code == 200
    assert (await api_client.post("/api/admin/v1/runtime/reload", headers=headers)).json()["accepted"] is True
    cleared = await api_client.put(
        "/api/admin/v1/settings",
        headers=headers,
        json={
            "bot_display_name": "Independent Status Assistant",
            "default_locale": "en",
            "conversation_ttl_seconds": 7200,
            "clear_bot_token": True,
            "expected_version": updated.json()["version"],
        },
    )
    assert cleared.json()["botTokenConfigured"] is False
    assert "botTokenHint" not in cleared.json()
    assert (await api_client.post("/api/admin/v1/auth/logout", headers=headers)).status_code == 200
    assert (await api_client.get("/api/admin/v1/auth/me")).status_code == 401
