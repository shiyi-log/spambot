from datetime import UTC, datetime

import pytest

from app.domain.states import ConversationState, RestrictionKind, RestrictionStatus
from app.domain.transitions import advance, start_transition
from app.messages.baseline import KEYBOARD_LAYOUTS, REFERENCE_BY_KEY
from app.messages.render import format_utc, render_reference


def test_unrestricted_flow() -> None:
    start = start_transition(RestrictionKind.UNRESTRICTED)
    assert start.next_state is ConversationState.UNRESTRICTED
    assert KEYBOARD_LAYOUTS[start.keyboard_key] == (
        ("button.unrestricted.thanks",),
        ("button.unrestricted.non_contacts",),
    )
    question = advance(start.next_state, "button.unrestricted.non_contacts")
    assert question.next_state is ConversationState.RECENTLY_LIMITED_QUESTION
    assert KEYBOARD_LAYOUTS[question.keyboard_key] == (("button.recent.yes", "button.recent.no"),)
    answer = advance(question.next_state, "button.recent.yes")
    assert answer.next_state is ConversationState.TERMINAL
    assert answer.remove_keyboard


def test_invalid_button_falls_back() -> None:
    result = advance(ConversationState.UNRESTRICTED, "button.limited.why")
    assert result.message_key == "message.generic_intro"
    assert result.remove_keyboard


@pytest.mark.parametrize(
    ("state", "button_key"),
    [
        (ConversationState.LIMITED, "button.limited.ok"),
        (ConversationState.LIMITED, "button.limited.release"),
        (ConversationState.WHY_REPORTED, "button.why.understand"),
    ],
)
def test_unverified_buttons_use_project_owned_fallback(state: ConversationState, button_key: str) -> None:
    result = advance(state, button_key)
    assert result.message_key == "message.generic_intro"
    assert REFERENCE_BY_KEY[result.message_key].evidence == "project-owned"
    assert result.next_state is ConversationState.TERMINAL
    assert result.remove_keyboard


def test_restriction_status_validation() -> None:
    with pytest.raises(ValueError):
        RestrictionStatus(RestrictionKind.LIMITED_UNTIL)
    with pytest.raises(ValueError):
        RestrictionStatus(RestrictionKind.UNRESTRICTED, datetime.now(UTC))


def test_limited_message_and_utc_format() -> None:
    until = datetime(2026, 2, 5, 4, 21, tzinfo=UTC)
    formatted = format_utc(until)
    assert formatted == "5 Feb 2026, 04:21 UTC"
    text = render_reference("message.limited", display_name="Test", limited_until_utc=formatted)
    assert text.startswith("Dear Test,")
    assert text.count(formatted) == 2


def test_all_keyboard_buttons_have_baselines() -> None:
    for rows in KEYBOARD_LAYOUTS.values():
        for row in rows:
            for button_key in row:
                assert REFERENCE_BY_KEY[button_key].kind == "button"
