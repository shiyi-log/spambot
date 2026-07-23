from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api import router
from app.auth import hash_password
from app.config import get_settings
from app.db import SessionFactory, create_schema
from app.models import AdminUser
from app.runtime import bot_runtime
from app.services.content import seed_content


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_schema()
    settings = get_settings()
    async with SessionFactory() as session:
        await seed_content(session)
        if settings.admin_password and not await session.scalar(
            select(AdminUser).where(AdminUser.username == settings.admin_username)
        ):
            session.add(
                AdminUser(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password.get_secret_value()),
                    role="admin",
                )
            )
            await session.commit()
    try:
        await bot_runtime.restart_from_settings()
    except Exception:
        bot_runtime.status.state = "error"
        bot_runtime.status.last_error = "startup_validation_failed"
    try:
        yield
    finally:
        await bot_runtime.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Telegram Status Assistant API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    app.include_router(router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()


def cli() -> None:
    parser = argparse.ArgumentParser(description="Unofficial Telegram account status assistant")
    parser.add_argument("--check", action="store_true", help="validate configuration without starting polling")
    parser.add_argument("--poll", action="store_true", help="start Telegram long polling")
    args = parser.parse_args()
    settings = get_settings()
    if args.check:
        print("configuration valid; bot token is " + ("configured" if settings.bot_token else "not configured"))
        return
    if args.poll:
        from app.runtime import configured_bot_token

        token = asyncio.run(configured_bot_token())
        if not token:
            parser.error("BOT_TOKEN is required for polling")
        from app.telegram import run_polling

        asyncio.run(run_polling(token))
        return
    parser.print_help()


if __name__ == "__main__":
    cli()
