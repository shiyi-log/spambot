import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base, SystemSetting
from app.runtime import BotRuntime, bot_token_configured, configured_bot_token
from app.secrets import decrypt_secret, encrypt_secret, secret_hint


def test_secret_encryption_round_trip() -> None:
    encrypted = encrypt_secret("test-token-value")
    assert encrypted != "test-token-value"
    assert decrypt_secret(encrypted) == "test-token-value"


def test_secret_hint_preserves_only_the_ends() -> None:
    assert secret_hint("123456789:abcdefghijklmnopqrstuvwxyzABCDE") == "1234••••••••BCDE"
    assert secret_hint("short") == "••••••••"


async def test_saved_bot_token_survives_service_restart() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add(
            SystemSetting(
                key="runtime",
                value={"botTokenEncrypted": encrypt_secret("saved-token"), "botTokenDisabled": False},
            )
        )
        await session.commit()
    assert await configured_bot_token(factory) == "saved-token"
    await engine.dispose()


def test_explicitly_cleared_token_overrides_environment() -> None:
    setting = SystemSetting(key="runtime", value={"botTokenDisabled": True})
    assert bot_token_configured(setting) is False


async def test_runtime_replaces_existing_polling_task(monkeypatch) -> None:
    started: list[str] = []
    cancelled: list[str] = []

    async def fake_poll(self, token: str) -> None:
        started.append(token)
        self.status.state = "running"
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(token)
            raise

    monkeypatch.setattr(BotRuntime, "_poll", fake_poll)
    runtime = BotRuntime()
    await runtime.start("first", "first_bot")
    assert runtime.status.state == "running"
    await runtime.start("second", "second_bot")
    assert started == ["first", "second"] and cancelled == ["first"]
    assert runtime.status.username == "second_bot"
    await runtime.stop()
    assert cancelled == ["first", "second"] and runtime.status.state == "stopped"
