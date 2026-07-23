from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import AdminSession, AdminUser, now_utc

SESSION_COOKIE = "spambot_admin_session"
SESSION_HOURS = 8
SESSION_IDLE_SECONDS = 60 * 60
LOGIN_WINDOW_SECONDS = 5 * 60
LOGIN_MAX_FAILURES = 5
password_hasher = PasswordHasher()
_login_failures: dict[str, list[float]] = {}


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def check_login_rate_limit(client_key: str) -> None:
    cutoff = time.monotonic() - LOGIN_WINDOW_SECONDS
    failures = [value for value in _login_failures.get(client_key, []) if value >= cutoff]
    _login_failures[client_key] = failures
    if len(failures) >= LOGIN_MAX_FAILURES:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many login attempts")


def record_login_failure(client_key: str) -> None:
    _login_failures.setdefault(client_key, []).append(time.monotonic())


def clear_login_failures(client_key: str) -> None:
    _login_failures.pop(client_key, None)


@dataclass(frozen=True)
class NewSession:
    token: str
    csrf_token: str
    expires_at: datetime


async def create_admin_session(session: AsyncSession, admin: AdminUser) -> NewSession:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    expires_at = now_utc() + timedelta(hours=SESSION_HOURS)
    session.add(
        AdminSession(
            admin_user_id=admin.id,
            token_hash=_digest(token),
            csrf_hash=_digest(csrf),
            expires_at=expires_at,
        )
    )
    admin.last_login_at = now_utc()
    await session.commit()
    return NewSession(token, csrf, expires_at)


async def rotate_csrf_token(request: Request, session: AsyncSession) -> str:
    token = request.cookies.get(SESSION_COOKIE, "")
    admin_session = await session.scalar(select(AdminSession).where(AdminSession.token_hash == _digest(token)))
    if not token or not admin_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid session")
    csrf = secrets.token_urlsafe(32)
    admin_session.csrf_hash = _digest(csrf)
    admin_session.last_seen_at = now_utc()
    await session.commit()
    return csrf


async def current_admin(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> AdminUser:
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")
    statement = (
        select(AdminUser, AdminSession)
        .join(AdminSession, AdminSession.admin_user_id == AdminUser.id)
        .where(AdminSession.token_hash == _digest(token), AdminUser.is_active.is_(True))
    )
    row = (await session.execute(statement)).first()
    if not row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid session")
    admin, admin_session = row
    expires_at = admin_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now_utc():
        await session.delete(admin_session)
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session expired")
    last_seen_at = admin_session.last_seen_at
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=UTC)
    if (now_utc() - last_seen_at).total_seconds() > SESSION_IDLE_SECONDS:
        await session.delete(admin_session)
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session idle timeout")
    admin_session.last_seen_at = now_utc()
    return admin


async def require_csrf(
    request: Request,
    admin: AdminUser = Depends(current_admin),
    session: AsyncSession = Depends(get_session),
) -> AdminUser:
    token = request.cookies.get(SESSION_COOKIE, "")
    csrf = request.headers.get("X-CSRF-Token", "")
    statement = select(AdminSession).where(AdminSession.token_hash == _digest(token))
    admin_session = await session.scalar(statement)
    if not csrf or not admin_session or not secrets.compare_digest(admin_session.csrf_hash, _digest(csrf)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid csrf token")
    return admin


def require_roles(*roles: str):
    async def dependency(admin: AdminUser = Depends(require_csrf)) -> AdminUser:
        if admin.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient permission")
        return admin

    return dependency
