from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from aiogram.types import ReplyKeyboardMarkup, ReplyKeyboardRemove
from httpx import ASGITransport, AsyncClient

from app.bot_service import BotReply
from app.domain.states import ConversationState
from app.main import cli, create_app
from app.telegram import _answer_reply, _conversation_ttl_seconds, _markup, create_dispatcher


class FakeState:
    def __init__(self, state: str | None = None, data: dict | None = None):
        self.state = state
        self.data = data or {}
        self.cleared = False

    async def clear(self):
        self.cleared = True
        self.state = None
        self.data = {}

    async def update_data(self, **values):
        self.data.update(values)

    async def set_state(self, value):
        self.state = value

    async def get_data(self):
        return self.data

    async def get_state(self):
        return self.state


class FakeMessage:
    def __init__(self, text: str):
        self.text = text
        self.from_user = SimpleNamespace(id=77, full_name="Test User")
        self.answers = []
        self.documents = []

    async def answer(self, text, reply_markup=None):
        self.answers.append((text, reply_markup))

    async def answer_document(self, document, caption=None, reply_markup=None):
        self.documents.append((document, caption, reply_markup))


class FakeConversationService:
    async def start(self, telegram_user_id: int, display_name: str):
        assert (telegram_user_id, display_name) == (77, "Test User")
        return BotReply(
            "start",
            (("First",), ("Second",)),
            False,
            ConversationState.UNRESTRICTED,
            4,
        )

    async def advance(self, telegram_user_id, state, version, visible_text, display_name="User"):
        assert telegram_user_id == 77 and version == 4 and visible_text
        return BotReply("done", None, True, ConversationState.TERMINAL, version)


def test_reply_markup_variants() -> None:
    keyboard = _markup(BotReply("text", (("A", "B"),), False, ConversationState.UNRESTRICTED, 1))
    assert isinstance(keyboard, ReplyKeyboardMarkup)
    assert [button.text for button in keyboard.keyboard[0]] == ["A", "B"]
    assert isinstance(
        _markup(BotReply("text", None, True, ConversationState.TERMINAL, 1)),
        ReplyKeyboardRemove,
    )
    assert _markup(BotReply("text", None, False, ConversationState.TERMINAL, 1)) is None


async def test_reply_combines_attachment_text_and_keyboard() -> None:
    message = FakeMessage("/start")
    reply = BotReply("text", (("A",),), False, ConversationState.UNRESTRICTED, 1, ".gitkeep")
    await _answer_reply(message, reply)
    assert len(message.documents) == 1
    assert message.documents[0][1] == "text"
    assert isinstance(message.documents[0][2], ReplyKeyboardMarkup)
    assert message.answers == []


async def test_long_attachment_reply_falls_back_to_two_messages() -> None:
    message = FakeMessage("/start")
    reply = BotReply("x" * 1025, None, False, ConversationState.TERMINAL, 1, ".gitkeep")
    await _answer_reply(message, reply)
    assert message.documents[0][1] is None
    assert message.answers[0][0] == "x" * 1025


async def test_dispatcher_handler_callbacks() -> None:
    dispatcher = create_dispatcher(FakeConversationService())
    handlers = dispatcher.sub_routers[0].observers["message"].handlers
    start_message = FakeMessage("/start")
    state = FakeState("terminal", {"content_version": 1})
    await handlers[0].callback(start_message, state)
    assert state.cleared and state.state == "unrestricted" and state.data["content_version"] == 4
    assert datetime.fromisoformat(state.data["started_at"]).tzinfo is not None
    assert isinstance(start_message.answers[0][1], ReplyKeyboardMarkup)

    text_message = FakeMessage("First")
    await handlers[1].callback(text_message, state)
    assert state.state == "terminal"
    assert isinstance(text_message.answers[0][1], ReplyKeyboardRemove)

    state.state = "invalid-state"
    fallback_message = FakeMessage("stale")
    await handlers[1].callback(fallback_message, state)
    assert fallback_message.answers[0][0] == "done"

    state.state = "unrestricted"
    state.data["started_at"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    expired_message = FakeMessage("First")
    await handlers[1].callback(expired_message, state)
    assert expired_message.answers[0][0] == "done"


async def test_conversation_ttl_uses_runtime_setting(monkeypatch) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models import Base, SystemSetting

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add(SystemSetting(key="runtime", value={"conversationTtlSeconds": 900}))
        await session.commit()
    assert await _conversation_ttl_seconds(factory) == 900
    await engine.dispose()


async def test_fastapi_health_without_startup_side_effects() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}


def test_cli_check_and_missing_poll_token(monkeypatch, capsys) -> None:
    monkeypatch.setattr("sys.argv", ["status-assistant", "--check"])
    cli()
    assert "configuration valid" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["status-assistant", "--poll"])
    with pytest.raises(SystemExit):
        cli()
