import json
from pathlib import Path

import pytest

from app.domain.states import ConversationState, RestrictionKind
from app.domain.transitions import advance, start_transition
from app.messages.baseline import KEYBOARD_LAYOUTS, REFERENCE_BY_KEY

FLOWS = json.loads((Path(__file__).parent / "fixtures/transcripts/known-flows.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("flow", FLOWS, ids=[flow["name"] for flow in FLOWS])
def test_known_transcript_flow(flow: dict) -> None:
    state = ConversationState.IDLE
    for index, step in enumerate(flow["steps"]):
        if index == 0:
            result = start_transition(RestrictionKind(flow["restriction"]))
        else:
            button_key = next(
                (key for key, item in REFERENCE_BY_KEY.items() if item.kind == "button" and item.text == step["input"]),
                "invalid",
            )
            result = advance(state, button_key)
        assert result.message_key == step["message"]
        assert result.next_state.value == step["state"]
        assert result.remove_keyboard is step.get("remove_keyboard", False)
        reference = REFERENCE_BY_KEY[result.message_key]
        assert reference.evidence == step["evidence"]
        assert reference.text.format(**flow.get("context", {})) == step["reply"]
        if result.keyboard_key:
            keyboard = [
                [REFERENCE_BY_KEY[button_key].text for button_key in row]
                for row in KEYBOARD_LAYOUTS[result.keyboard_key]
            ]
            assert keyboard == step["keyboard"]
        else:
            assert "keyboard" not in step
        state = result.next_state


def test_repeated_start_resets_the_transcript() -> None:
    state = advance(ConversationState.UNRESTRICTED, "button.unrestricted.non_contacts").next_state
    assert state is ConversationState.RECENTLY_LIMITED_QUESTION
    restarted = start_transition(RestrictionKind.UNRESTRICTED)
    assert restarted.next_state is ConversationState.UNRESTRICTED
    assert restarted.message_key == "message.unrestricted"
