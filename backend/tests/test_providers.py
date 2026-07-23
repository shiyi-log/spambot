from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domain.states import RestrictionKind
from app.models import Base, TelegramUserRestriction
from app.providers.restriction import DatabaseRestrictionProvider, FixtureRestrictionProvider


async def test_database_and_fixture_providers() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add(TelegramUserRestriction(telegram_user_id=100, kind="unrestricted"))
        session.add(
            TelegramUserRestriction(
                telegram_user_id=101,
                kind="limited_until",
                limited_until=datetime(2026, 8, 1, 12, tzinfo=UTC),
            )
        )
        await session.commit()
    provider = DatabaseRestrictionProvider(factory)
    assert (await provider.get_status(100)).kind is RestrictionKind.UNRESTRICTED
    limited = await provider.get_status(101)
    assert limited.kind is RestrictionKind.LIMITED_UNTIL
    assert limited.limited_until is not None and limited.limited_until.tzinfo is UTC
    assert (await provider.get_status(999)).kind is RestrictionKind.UNKNOWN
    fixture = FixtureRestrictionProvider(Path(__file__).parents[1] / "fixtures/restrictions.example.json")
    assert (await fixture.get_status(10001)).kind is RestrictionKind.LIMITED_UNTIL
    assert (await fixture.get_status(10002)).kind is RestrictionKind.UNKNOWN
    await engine.dispose()
