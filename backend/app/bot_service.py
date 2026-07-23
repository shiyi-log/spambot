from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.states import ConversationState, RestrictionStatus, TransitionResult
from app.domain.transitions import advance, start_transition
from app.messages.render import format_utc
from app.models import ConversationEvent, TelegramUserRestriction, now_utc
from app.providers.restriction import RestrictionStatusProvider
from app.services.content import ManagedContent, content_at_version, published_content


@dataclass(frozen=True)
class BotReply:
    text: str
    keyboard: tuple[tuple[str, ...], ...] | None
    remove_keyboard: bool
    next_state: ConversationState
    content_version: int
    attachment_path: str | None = None


class ConversationService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], provider: RestrictionStatusProvider):
        self.session_factory = session_factory
        self.provider = provider

    async def start(self, telegram_user_id: int, display_name: str) -> BotReply:
        await self._collect_user(telegram_user_id, display_name)
        async with self.session_factory() as session:
            content = await published_content(session)
        try:
            restriction = await self.provider.get_status(telegram_user_id)
            result = start_transition(restriction.kind)
        except Exception:
            restriction = None
            result = TransitionResult(ConversationState.TERMINAL, "message.status_unavailable", remove_keyboard=True)
        reply = self._render(result, content, display_name, restriction)
        await self._record(telegram_user_id, ConversationState.IDLE, "/start", result, content.version)
        return reply

    async def advance(
        self,
        telegram_user_id: int,
        state: ConversationState,
        content_version: int,
        visible_text: str,
        display_name: str = "User",
    ) -> BotReply:
        await self._collect_user(telegram_user_id, display_name)
        async with self.session_factory() as session:
            content = await content_at_version(session, content_version)
        button_key = self._resolve_button(content, state, visible_text)
        result = advance(state, button_key or "invalid")
        reply = self._render(result, content, display_name, None)
        await self._record(telegram_user_id, state, button_key or "invalid", result, content.version)
        return reply

    @staticmethod
    def _resolve_button(content: ManagedContent, state: ConversationState, visible_text: str) -> str | None:
        prefix = {
            ConversationState.UNRESTRICTED: "button.unrestricted.",
            ConversationState.RECENTLY_LIMITED_QUESTION: "button.recent.",
            ConversationState.LIMITED: "button.limited.",
            ConversationState.WHY_REPORTED: "button.why.",
        }.get(state)
        if prefix is None:
            return None
        normalized = visible_text.strip().casefold()
        return next(
            (
                key
                for key, text in content.texts.items()
                if key.startswith(prefix) and text.strip().casefold() == normalized
            ),
            None,
        )

    @staticmethod
    def _render(
        result: TransitionResult,
        content: ManagedContent,
        display_name: str,
        restriction: RestrictionStatus | None,
    ) -> BotReply:
        values = {"display_name": display_name}
        if restriction and restriction.limited_until:
            values["limited_until_utc"] = format_utc(restriction.limited_until)
        text = content.texts[result.message_key].format(**values)
        return BotReply(
            text=text,
            attachment_path=content.attachment_paths.get(result.message_key),
            keyboard=content.keyboards.get(result.keyboard_key) if result.keyboard_key else None,
            remove_keyboard=result.remove_keyboard,
            next_state=result.next_state,
            content_version=content.version,
        )

    async def _collect_user(self, telegram_user_id: int, display_name: str) -> None:
        if telegram_user_id <= 0:
            return
        async with self.session_factory() as session:
            item = await session.scalar(
                select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == telegram_user_id)
            )
            if item is None:
                session.add(
                    TelegramUserRestriction(
                        telegram_user_id=telegram_user_id,
                        display_name=display_name,
                        kind="limited_until",
                        limited_until=now_utc() + timedelta(days=7),
                    )
                )
            elif item.display_name != display_name:
                item.display_name = display_name
                item.updated_at = now_utc()
            await session.commit()

    async def _record(
        self,
        telegram_user_id: int,
        from_state: ConversationState,
        input_key: str,
        result: TransitionResult,
        content_version: int,
    ) -> None:
        async with self.session_factory() as session:
            session.add(
                ConversationEvent(
                    telegram_user_id=telegram_user_id,
                    content_version=content_version,
                    from_state=from_state.value,
                    input_key=input_key,
                    to_state=result.next_state.value,
                    message_key=result.message_key,
                    trace_id=uuid.uuid4().hex,
                )
            )
            await session.commit()
