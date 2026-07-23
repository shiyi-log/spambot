from __future__ import annotations

import logging
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import FSInputFile, KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot_service import BotReply, ConversationService
from app.config import get_settings
from app.db import SessionFactory
from app.domain.states import ConversationState
from app.models import SystemSetting
from app.providers.restriction import DatabaseRestrictionProvider
from app.services.content import resolve_attachment_path

logger = logging.getLogger(__name__)


def _markup(reply: BotReply):
    if reply.remove_keyboard:
        return ReplyKeyboardRemove()
    if reply.keyboard:
        return ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=label) for label in row] for row in reply.keyboard],
            resize_keyboard=True,
        )
    return None


async def _answer_reply(message: Message, reply: BotReply) -> None:
    if reply.attachment_path:
        try:
            document = FSInputFile(resolve_attachment_path(reply.attachment_path))
            if len(reply.text) <= 1024:
                await message.answer_document(document, caption=reply.text, reply_markup=_markup(reply))
                return
            await message.answer_document(document)
        except (OSError, ValueError):
            logger.warning("Configured reply attachment is unavailable", extra={"attachment": reply.attachment_path})
    await message.answer(reply.text, reply_markup=_markup(reply))


async def _conversation_ttl_seconds(
    session_factory: async_sessionmaker[AsyncSession] = SessionFactory,
) -> int:
    async with session_factory() as session:
        setting = await session.get(SystemSetting, "runtime")
    if setting:
        value = setting.value.get("conversationTtlSeconds")
        if isinstance(value, int):
            return value
    return get_settings().conversation_ttl_seconds


def create_dispatcher(service: ConversationService | None = None) -> Dispatcher:
    service = service or ConversationService(SessionFactory, DatabaseRestrictionProvider(SessionFactory))
    router = Router()

    @router.message(CommandStart())
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()
        user = message.from_user
        reply = await service.start(user.id, user.full_name if user else "User")
        await state.update_data(content_version=reply.content_version, started_at=datetime.now(UTC).isoformat())
        await state.set_state(reply.next_state.value)
        await _answer_reply(message, reply)

    @router.message(F.text)
    async def text(message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        current = await state.get_state()
        user = message.from_user
        try:
            started_at = datetime.fromisoformat(data["started_at"])
            if (datetime.now(UTC) - started_at).total_seconds() > await _conversation_ttl_seconds():
                raise ValueError("conversation expired")
            conversation_state = ConversationState(current or ConversationState.IDLE)
            version = int(data.get("content_version", 1))
            reply = await service.advance(
                user.id if user else 0,
                conversation_state,
                version,
                message.text or "",
                user.full_name if user else "User",
            )
        except (ValueError, KeyError):
            reply = await service.advance(
                user.id if user else 0, ConversationState.IDLE, int(data.get("content_version", 1)), message.text or ""
            )
        await state.set_state(reply.next_state.value)
        await _answer_reply(message, reply)

    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(router)
    return dispatcher


async def run_polling(token: str) -> None:
    async with Bot(token) as bot:
        await create_dispatcher().start_polling(bot)
