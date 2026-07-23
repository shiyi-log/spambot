from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    bot_token: SecretStr | None = None
    database_url: str = "sqlite+aiosqlite:///./spambot.sqlite3"
    app_secret_key: SecretStr = SecretStr("development-only-change-me")
    admin_username: str = "admin"
    admin_password: SecretStr | None = None
    admin_origins: str = "http://localhost:5173"
    admin_cookie_secure: bool = False
    log_level: str = "INFO"
    default_locale: str = "en"
    conversation_ttl_seconds: int = 3600
    attachments_root: str = "../attachments"

    @property
    def origins(self) -> list[str]:
        return [item.strip() for item in self.admin_origins.split(",") if item.strip()]

    @property
    def attachment_directory(self) -> Path:
        path = Path(self.attachments_root)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[1] / path
        return path.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
