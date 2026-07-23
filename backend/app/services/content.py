from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from string import Formatter

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.messages.baseline import CONTENTS, KEYBOARD_LAYOUTS
from app.models import ContentItem, ContentRelease, ContentVersion, now_utc

STATE_BY_BUTTON_PREFIX = {
    "button.unrestricted.": "unrestricted",
    "button.recent.": "recently_limited_question",
    "button.limited.": "limited",
    "button.why.": "why_reported",
}

TRANSITION_BY_BUTTON_KEY = {
    "button.unrestricted.thanks": "message.thanks",
    "button.unrestricted.non_contacts": "message.recently_limited_question",
    "button.recent.yes": "message.recently_limited_yes",
    "button.recent.no": "message.recently_limited_no",
    "button.limited.ok": "project-owned-fallback",
    "button.limited.why": "message.why_reported",
    "button.limited.release": "project-owned-fallback",
    "button.why.understand": "project-owned-fallback",
    "button.why.more": "message.tell_me_more",
}


@dataclass(frozen=True)
class ManagedContent:
    version: int
    texts: dict[str, str]
    attachment_paths: dict[str, str | None]
    keyboards: dict[str, tuple[tuple[str, ...], ...]]


def _state_scope(key: str) -> str | None:
    return next((state for prefix, state in STATE_BY_BUTTON_PREFIX.items() if key.startswith(prefix)), None)


def validate_content(texts: dict[str, str]) -> None:
    missing = {item.key for item in CONTENTS} - texts.keys()
    if missing:
        raise ValueError(f"missing content keys: {', '.join(sorted(missing))}")
    for item in CONTENTS:
        text = texts[item.key].strip()
        if not text:
            raise ValueError(f"content cannot be blank: {item.key}")
        if item.kind == "button" and (len(text) > 64 or text.startswith("/")):
            raise ValueError(f"invalid button label: {item.key}")
        if item.kind == "message" and len(texts[item.key]) > 4096:
            raise ValueError(f"message exceeds Telegram limit: {item.key}")
        required_fields = {field for _, field, _, _ in Formatter().parse(item.text) if field}
        actual_fields = {field for _, field, _, _ in Formatter().parse(texts[item.key]) if field}
        if actual_fields != required_fields:
            raise ValueError(f"placeholder mismatch for {item.key}: expected {sorted(required_fields)}")
    for state in set(STATE_BY_BUTTON_PREFIX.values()):
        labels = [texts[item.key].strip().casefold() for item in CONTENTS if _state_scope(item.key) == state]
        if len(labels) != len(set(labels)):
            raise ValueError(f"duplicate button labels in state: {state}")


def resolve_attachment_path(value: str, root: Path | None = None) -> Path:
    relative = Path(value.strip())
    if not value.strip() or relative.is_absolute() or ".." in relative.parts:
        raise ValueError("attachment path must be relative to the attachments directory")
    base = (root or get_settings().attachment_directory).resolve()
    resolved = (base / relative).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("attachment path must stay inside the attachments directory")
    if not resolved.is_file():
        raise ValueError(f"attachment file does not exist: {value}")
    return resolved


def validate_attachments(paths: dict[str, str | None], root: Path | None = None) -> None:
    kinds = {item.key: item.kind for item in CONTENTS}
    unknown = paths.keys() - kinds.keys()
    if unknown:
        raise ValueError(f"unknown attachment keys: {sorted(unknown)}")
    for key, value in paths.items():
        if value and kinds[key] != "message":
            raise ValueError(f"attachments are only supported for messages: {key}")
        if value:
            resolve_attachment_path(value, root)


async def seed_content(session: AsyncSession) -> ContentRelease:
    existing = await session.scalar(select(ContentRelease).where(ContentRelease.status == "published"))
    if existing:
        items = list((await session.scalars(select(ContentItem).where(ContentItem.kind == "button"))).all())
        changed = False
        for item in items:
            transition_key = TRANSITION_BY_BUTTON_KEY.get(item.key)
            if item.transition_key != transition_key:
                item.transition_key = transition_key
                changed = True
        if changed:
            await session.commit()
        return existing
    positions = {
        button_key: (row_index, column_index)
        for rows in KEYBOARD_LAYOUTS.values()
        for row_index, row in enumerate(rows)
        for column_index, button_key in enumerate(row)
    }
    items: list[ContentItem] = []
    for baseline in CONTENTS:
        item = ContentItem(
            key=baseline.key,
            kind=baseline.kind,
            reference_text=baseline.text,
            evidence_level=baseline.evidence,
            state_scope=_state_scope(baseline.key),
            transition_key=TRANSITION_BY_BUTTON_KEY.get(baseline.key),
        )
        session.add(item)
        items.append(item)
    await session.flush()
    release = ContentRelease(version=1, status="published", published_at=now_utc())
    session.add(release)
    await session.flush()
    for item in items:
        row, column = positions.get(item.key, (None, None))
        session.add(
            ContentVersion(
                release_id=release.id,
                item_id=item.id,
                text=item.reference_text,
                attachment_path=None,
                row_index=row,
                column_index=column,
            )
        )
    await session.commit()
    return release


async def published_content(session: AsyncSession) -> ManagedContent:
    statement = (
        select(ContentRelease)
        .where(ContentRelease.status == "published")
        .options(selectinload(ContentRelease.contents).selectinload(ContentVersion.item))
        .order_by(ContentRelease.version.desc())
    )
    release = await session.scalar(statement)
    if not release:
        release = await seed_content(session)
        release = await session.scalar(statement)
    assert release is not None
    texts = {entry.item.key: entry.text for entry in release.contents}
    attachment_paths = {
        entry.item.key: entry.attachment_path for entry in release.contents if entry.item.kind == "message"
    }
    validate_content(texts)
    keyboards = {
        keyboard_key: tuple(tuple(texts[button_key] for button_key in row) for row in rows)
        for keyboard_key, rows in KEYBOARD_LAYOUTS.items()
    }
    return ManagedContent(release.version, texts, attachment_paths, keyboards)


async def content_at_version(session: AsyncSession, version: int) -> ManagedContent:
    entries = await _release_entries(session, version)
    if not entries:
        raise ValueError("content version not found")
    texts = {entry.item.key: entry.text for entry in entries}
    attachment_paths = {entry.item.key: entry.attachment_path for entry in entries if entry.item.kind == "message"}
    validate_content(texts)
    keyboards = {
        keyboard_key: tuple(tuple(texts[button_key] for button_key in row) for row in rows)
        for keyboard_key, rows in KEYBOARD_LAYOUTS.items()
    }
    return ManagedContent(version, texts, attachment_paths, keyboards)


async def publish_content(
    session: AsyncSession,
    changes: dict[str, str],
    *,
    attachment_changes: dict[str, str | None] | None = None,
    admin_user_id: int | None = None,
    rolled_back_from: int | None = None,
) -> ContentRelease:
    current = await published_content(session)
    texts = {**current.texts, **changes}
    attachment_paths = {
        key: value.strip() if value and value.strip() else None
        for key, value in {**current.attachment_paths, **(attachment_changes or {})}.items()
    }
    validate_content(texts)
    validate_attachments(attachment_paths)
    next_version = (await session.scalar(select(func.max(ContentRelease.version))) or 0) + 1
    items = list((await session.scalars(select(ContentItem))).all())
    release = ContentRelease(
        version=next_version,
        status="published",
        created_by_id=admin_user_id,
        published_at=now_utc(),
        rolled_back_from=rolled_back_from,
    )
    session.add(release)
    await session.flush()
    for item in items:
        prior = next(entry for entry in (await _release_entries(session, current.version)) if entry.item_id == item.id)
        session.add(
            ContentVersion(
                release_id=release.id,
                item_id=item.id,
                text=texts[item.key],
                attachment_path=attachment_paths.get(item.key),
                row_index=prior.row_index,
                column_index=prior.column_index,
            )
        )
    await session.execute(
        ContentRelease.__table__.update()
        .where(ContentRelease.status == "published", ContentRelease.id != release.id)
        .values(status="archived")
    )
    await session.flush()
    return release


async def _release_entries(session: AsyncSession, version: int) -> list[ContentVersion]:
    statement = (
        select(ContentVersion)
        .join(ContentRelease)
        .where(ContentRelease.version == version)
        .options(selectinload(ContentVersion.item))
    )
    return list((await session.scalars(statement)).all())


async def rollback_content(session: AsyncSession, version: int, admin_user_id: int | None = None) -> ContentRelease:
    entries = await _release_entries(session, version)
    if not entries:
        raise ValueError("content version not found")
    return await publish_content(
        session,
        {entry.item.key: entry.text for entry in entries},
        attachment_changes={entry.item.key: entry.attachment_path for entry in entries if entry.item.kind == "message"},
        admin_user_id=admin_user_id,
        rolled_back_from=version,
    )
