from __future__ import annotations

from datetime import UTC, datetime

from app.messages.baseline import REFERENCE_BY_KEY


def format_utc(value: datetime) -> str:
    utc = value.astimezone(UTC)
    return f"{utc.day} {utc.strftime('%b %Y, %H:%M')} UTC"


def render_reference(message_key: str, **context: object) -> str:
    return REFERENCE_BY_KEY[message_key].text.format(**context)
