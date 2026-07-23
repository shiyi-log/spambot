from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    username: str
    password: str


class AdminCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=200)
    role: str = Field(pattern=r"^(viewer|operator|admin)$")


class AdminUpdateRequest(BaseModel):
    role: str = Field(pattern=r"^(viewer|operator|admin)$")
    is_active: bool


class RestrictionUpdate(BaseModel):
    kind: str
    limited_until: datetime | None = None
    display_name: str = Field(default="", max_length=191)
    internal_reason: str = Field(default="", max_length=2000)
    version: int | None = None

    @model_validator(mode="after")
    def validate_status(self):
        allowed = {"unrestricted", "limited_until", "unknown"}
        if self.kind not in allowed:
            raise ValueError("invalid restriction kind")
        if self.kind == "limited_until" and (self.limited_until is None or self.limited_until.tzinfo is None):
            raise ValueError("limited_until requires a timezone-aware value")
        if self.kind != "limited_until" and self.limited_until is not None:
            raise ValueError("limited_until is only valid for limited status")
        return self


class ContentPreviewRequest(BaseModel):
    changes: dict[str, str]
    attachment_paths: dict[str, str | None] = Field(default_factory=dict)


class ContentPublishRequest(ContentPreviewRequest):
    expected_version: int


class ContentDraftUpdate(BaseModel):
    text: str
    attachment_path: str | None = Field(default=None, max_length=500)
    base_version: int
    expected_revision: int | None = None


class SettingsUpdate(BaseModel):
    bot_display_name: str = Field(min_length=1, max_length=100)
    default_locale: str = Field(pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$")
    conversation_ttl_seconds: int = Field(ge=60, le=86400)
    bot_token: str | None = Field(default=None, min_length=20, max_length=256)
    clear_bot_token: bool = False
    expected_version: int

    @model_validator(mode="after")
    def validate_bot_token_action(self):
        if self.bot_token and self.clear_bot_token:
            raise ValueError("bot_token and clear_bot_token cannot be used together")
        return self
