from __future__ import annotations

import json
from datetime import UTC
from pathlib import Path
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.states import RestrictionKind, RestrictionStatus
from app.models import TelegramUserRestriction


class RestrictionStatusProvider(Protocol):
    async def get_status(self, telegram_user_id: int) -> RestrictionStatus: ...


class DatabaseRestrictionProvider:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def get_status(self, telegram_user_id: int) -> RestrictionStatus:
        async with self.session_factory() as session:
            item = await session.scalar(
                select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == telegram_user_id)
            )
            if item is None:
                return RestrictionStatus(RestrictionKind.UNKNOWN)
            limited_until = item.limited_until
            if limited_until is not None and limited_until.tzinfo is None:
                limited_until = limited_until.replace(tzinfo=UTC)
            return RestrictionStatus(RestrictionKind(item.kind), limited_until)


class FixtureRestrictionProvider:
    def __init__(self, path: str | Path):
        self.data = json.loads(Path(path).read_text(encoding="utf-8"))

    async def get_status(self, telegram_user_id: int) -> RestrictionStatus:
        raw = self.data.get("users", {}).get(str(telegram_user_id), self.data.get("default", {"kind": "unknown"}))
        from datetime import datetime

        until = (
            datetime.fromisoformat(raw["limited_until"].replace("Z", "+00:00")) if raw.get("limited_until") else None
        )
        return RestrictionStatus(RestrictionKind(raw["kind"]), until)
