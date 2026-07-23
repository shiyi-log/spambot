from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bot_service import ConversationService
from app.domain.states import ConversationState, RestrictionKind, RestrictionStatus
from app.models import Base, TelegramUserRestriction
from app.services.content import publish_content


class Provider:
    def __init__(self, status):
        self.status = status

    async def get_status(self, telegram_user_id: int):
        del telegram_user_id
        if isinstance(self.status, Exception):
            raise self.status
        return self.status


async def _service(status):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, factory, ConversationService(factory, Provider(status))


async def test_versioned_button_routing_survives_publish() -> None:
    engine, factory, service = await _service(RestrictionStatus(RestrictionKind.UNRESTRICTED))
    start = await service.start(10, "Test")
    assert start.content_version == 1
    assert start.keyboard[0] == ("Cool, thanks",)
    async with factory() as session:
        await publish_content(
            session,
            {"button.unrestricted.thanks": "All good"},
            attachment_changes={"message.unrestricted": ".gitkeep"},
        )
        await session.commit()
    old_reply = await service.advance(10, start.next_state, start.content_version, "Cool, thanks")
    assert old_reply.text.startswith("No problem")
    new_start = await service.start(10, "Test")
    assert new_start.keyboard[0] == ("All good",)
    assert new_start.attachment_path == ".gitkeep"
    invalid = await service.advance(10, new_start.next_state, new_start.content_version, "Cool, thanks")
    assert invalid.next_state is ConversationState.TERMINAL
    await engine.dispose()


async def test_limited_and_provider_failure() -> None:
    status = RestrictionStatus(RestrictionKind.LIMITED_UNTIL, datetime(2026, 8, 1, 12, tzinfo=UTC))
    engine, _, service = await _service(status)
    reply = await service.start(11, "Ada")
    assert reply.next_state is ConversationState.LIMITED
    assert "1 Aug 2026, 12:00 UTC" in reply.text
    details = await service.advance(11, reply.next_state, reply.content_version, "Why was I reported?")
    assert details.next_state is ConversationState.WHY_REPORTED
    understood = await service.advance(11, details.next_state, details.content_version, "I understand, thanks")
    assert understood.next_state is ConversationState.TERMINAL and understood.remove_keyboard
    ok = await service.advance(11, reply.next_state, reply.content_version, "OK")
    assert ok.next_state is ConversationState.TERMINAL and ok.remove_keyboard
    release = await service.advance(11, reply.next_state, reply.content_version, "I was wrong, please release me now")
    assert release.next_state is ConversationState.TERMINAL and release.remove_keyboard
    await engine.dispose()


async def test_conversation_collects_user_without_overwriting_restriction() -> None:
    engine, factory, service = await _service(RestrictionStatus(RestrictionKind.UNRESTRICTED))
    await service.start(88, "First Name")
    async with factory() as session:
        item = await session.scalar(
            select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == 88)
        )
        assert item is not None
        assert item.display_name == "First Name" and item.kind == "limited_until"
        assert item.limited_until is not None
        item.kind = "limited_until"
        item.internal_reason = "admin decision"
        await session.commit()
    await service.advance(88, ConversationState.UNRESTRICTED, 1, "Cool, thanks", "Updated Name")
    async with factory() as session:
        item = await session.scalar(
            select(TelegramUserRestriction).where(TelegramUserRestriction.telegram_user_id == 88)
        )
        assert item is not None
        assert item.display_name == "Updated Name"
        assert item.kind == "limited_until" and item.internal_reason == "admin decision"
    await engine.dispose()

    engine, _, service = await _service(RuntimeError("offline"))
    unavailable = await service.start(12, "Ada")
    assert unavailable.remove_keyboard
    assert "try again later" in unavailable.text
    await engine.dispose()
