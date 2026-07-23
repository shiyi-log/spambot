from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request

from app.auth import (
    LOGIN_MAX_FAILURES,
    SESSION_COOKIE,
    _digest,
    check_login_rate_limit,
    clear_login_failures,
    current_admin,
    record_login_failure,
)
from app.models import AdminSession, AdminUser, Base, now_utc


def test_login_rate_limit() -> None:
    key = "rate-limit-test"
    clear_login_failures(key)
    for _ in range(LOGIN_MAX_FAILURES):
        record_login_failure(key)
    with pytest.raises(HTTPException) as error:
        check_login_rate_limit(key)
    assert error.value.status_code == 429
    clear_login_failures(key)
    check_login_rate_limit(key)


async def test_idle_session_is_deleted() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with factory() as session:
        admin = AdminUser(username="idle", password_hash="unused", role="admin")
        session.add(admin)
        await session.flush()
        session.add(
            AdminSession(
                admin_user_id=admin.id,
                token_hash=_digest("idle-token"),
                csrf_hash=_digest("csrf"),
                expires_at=now_utc() + timedelta(hours=1),
                last_seen_at=now_utc() - timedelta(hours=2),
            )
        )
        await session.commit()
        request = Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "headers": [(b"cookie", f"{SESSION_COOKIE}=idle-token".encode())],
            }
        )
        with pytest.raises(HTTPException) as error:
            await current_admin(request, session)
        assert error.value.detail == "session idle timeout"
    await engine.dispose()
