from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db import SessionFactory
from app.models import SystemSetting
from app.secrets import decrypt_secret
from app.telegram import create_dispatcher

logger = logging.getLogger(__name__)


def bot_token_configured(setting: SystemSetting | None) -> bool:
    if setting and setting.value.get("botTokenDisabled") is True:
        return False
    if setting and setting.value.get("botTokenEncrypted"):
        return True
    return get_settings().bot_token is not None


async def configured_bot_token(
    session_factory: async_sessionmaker[AsyncSession] = SessionFactory,
) -> str | None:
    async with session_factory() as session:
        setting = await session.get(SystemSetting, "runtime")
    if setting and setting.value.get("botTokenDisabled") is True:
        return None
    encrypted = setting.value.get("botTokenEncrypted") if setting else None
    if isinstance(encrypted, str) and encrypted:
        return decrypt_secret(encrypted)
    token = get_settings().bot_token
    return token.get_secret_value() if token else None


@dataclass
class RuntimeStatus:
    state: str = "stopped"
    username: str | None = None
    last_error: str | None = None


class BotRuntime:
    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._bot: Bot | None = None
        self.status = RuntimeStatus()

    async def validate_token(self, token: str) -> str:
        async with Bot(token) as bot:
            me = await bot.get_me()
        return me.username or str(me.id)

    async def start(self, token: str, username: str | None = None) -> None:
        await self.stop()
        self.status = RuntimeStatus(state="starting", username=username)
        self._task = asyncio.create_task(self._poll(token), name="telegram-bot-polling")
        await asyncio.sleep(0)

    async def restart_from_settings(self) -> bool:
        token = await configured_bot_token()
        if not token:
            await self.stop()
            return False
        username = await self.validate_token(token)
        await self.start(token, username)
        return True

    async def stop(self) -> None:
        task, bot = self._task, self._bot
        self._task = None
        self._bot = None
        if bot:
            await bot.session.close()
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self.status.state = "stopped"

    async def _poll(self, token: str) -> None:
        bot = Bot(token)
        self._bot = bot
        try:
            me = await bot.get_me()
            self.status.username = me.username or str(me.id)
            self.status.state = "running"
            await create_dispatcher().start_polling(bot, handle_signals=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Telegram polling stopped unexpectedly")
            self.status.state = "error"
            self.status.last_error = type(exc).__name__
        finally:
            await bot.session.close()
            if self._bot is bot:
                self._bot = None


bot_runtime = BotRuntime()
