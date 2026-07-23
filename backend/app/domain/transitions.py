from __future__ import annotations

from app.domain.states import ConversationState, RestrictionKind, TransitionResult

_TRANSITIONS: dict[tuple[ConversationState, str], TransitionResult] = {
    (ConversationState.UNRESTRICTED, "button.unrestricted.thanks"): TransitionResult(
        ConversationState.TERMINAL, "message.thanks", remove_keyboard=True
    ),
    (ConversationState.UNRESTRICTED, "button.unrestricted.non_contacts"): TransitionResult(
        ConversationState.RECENTLY_LIMITED_QUESTION,
        "message.recently_limited_question",
        "keyboard.recent",
    ),
    (ConversationState.RECENTLY_LIMITED_QUESTION, "button.recent.yes"): TransitionResult(
        ConversationState.TERMINAL, "message.recently_limited_yes", remove_keyboard=True
    ),
    (ConversationState.RECENTLY_LIMITED_QUESTION, "button.recent.no"): TransitionResult(
        ConversationState.TERMINAL, "message.recently_limited_no", remove_keyboard=True
    ),
    (ConversationState.LIMITED, "button.limited.why"): TransitionResult(
        ConversationState.WHY_REPORTED, "message.why_reported", "keyboard.why"
    ),
    (ConversationState.WHY_REPORTED, "button.why.more"): TransitionResult(
        ConversationState.TERMINAL, "message.tell_me_more", remove_keyboard=True
    ),
}


def start_transition(kind: RestrictionKind) -> TransitionResult:
    if kind is RestrictionKind.UNRESTRICTED:
        return TransitionResult(ConversationState.UNRESTRICTED, "message.unrestricted", "keyboard.unrestricted")
    if kind is RestrictionKind.LIMITED_UNTIL:
        return TransitionResult(ConversationState.LIMITED, "message.limited", "keyboard.limited")
    return TransitionResult(ConversationState.TERMINAL, "message.status_unavailable", remove_keyboard=True)


def advance(state: ConversationState, button_key: str) -> TransitionResult:
    return _TRANSITIONS.get(
        (state, button_key),
        TransitionResult(ConversationState.TERMINAL, "message.generic_intro", remove_keyboard=True),
    )
