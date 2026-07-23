from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class RestrictionKind(StrEnum):
    UNRESTRICTED = "unrestricted"
    LIMITED_UNTIL = "limited_until"
    UNKNOWN = "unknown"


class ConversationState(StrEnum):
    IDLE = "idle"
    UNRESTRICTED = "unrestricted"
    RECENTLY_LIMITED_QUESTION = "recently_limited_question"
    LIMITED = "limited"
    WHY_REPORTED = "why_reported"
    TERMINAL = "terminal"


@dataclass(frozen=True)
class RestrictionStatus:
    kind: RestrictionKind
    limited_until: datetime | None = None

    def __post_init__(self) -> None:
        if self.kind is RestrictionKind.LIMITED_UNTIL:
            if self.limited_until is None or self.limited_until.tzinfo is None:
                raise ValueError("limited_until requires a timezone-aware datetime")
        elif self.limited_until is not None:
            raise ValueError("limited_until is only valid for limited status")


@dataclass(frozen=True)
class TransitionResult:
    next_state: ConversationState
    message_key: str
    keyboard_key: str | None = None
    remove_keyboard: bool = False
