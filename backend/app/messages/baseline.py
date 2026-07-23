from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BaselineContent:
    key: str
    kind: str
    text: str
    evidence: str


CONTENTS = (
    BaselineContent(
        "message.unrestricted",
        "message",
        "Good news, no limits are currently applied to your account. You’re free as a bird!",
        "exact-current",
    ),
    BaselineContent(
        "message.thanks",
        "message",
        "No problem. Send /start if you need me again.",
        "exact-current",
    ),
    BaselineContent(
        "message.recently_limited_question",
        "message",
        "Has your account been limited recently?",
        "exact-current",
    ),
    BaselineContent(
        "message.recently_limited_yes",
        "message",
        "Sometimes the limitations have after-effects that can last up to 24 hours. Please try again tomorrow!\n\n"
        "It is also possible that you did too many similar actions at once — such limits are temporary and will soon "
        "be removed automatically. Please try later or subscribe to Telegram Premium to get less strict limits.",
        "exact-current",
    ),
    BaselineContent(
        "message.recently_limited_no",
        "message",
        "It is possible that you did too many similar actions at once — such limits are temporary and will soon be "
        "removed automatically. Please try later or subscribe to Telegram Premium to get less strict limits.",
        "exact-current",
    ),
    BaselineContent(
        "message.limited",
        "message",
        "Dear {display_name},\n"
        "I’m afraid some Telegram users found your messages annoying and forwarded them to our team of moderators "
        "for inspection. The moderators have confirmed the report and your account is now limited until "
        "{limited_until_utc}.\n\n"
        "While the account is limited, you will not be able to do certain things on Telegram, like writing to "
        "strangers who haven’t contacted you first or adding them to groups and channels.\n\n"
        "Your account will be automatically released on {limited_until_utc}. Please note, that if you keep doing what "
        "got you limited and users report you again, the limitations will last longer next time.",
        "exact-history",
    ),
    BaselineContent(
        "message.why_reported",
        "message",
        "People usually don’t like it when strangers contact them — so they will report you if they find your "
        "messages annoying. And if our moderators confirm the report, your account will be limited. Please only "
        "contact people if you're sure that they are expecting messages from you.",
        "exact-history",
    ),
    BaselineContent(
        "message.tell_me_more",
        "message",
        "It really doesn‘t matter what you send, as long as the receivers find it unwelcome. It could have been a "
        "photo, an invite link or a chain letter. Please only send messages when you are sure people won’t mind "
        "getting them.\n\nAs a general rule, people don’t like receiving unsolicited advertisements, links, invite "
        "links to groups or channels, random photos and, above all, anything related to commerce or promotion of any "
        "kind.\n\nOur moderators check all reports, so if you send annoying content to strangers you will be blocked.",
        "exact-history",
    ),
    BaselineContent(
        "message.generic_intro",
        "message",
        "Hello! I’m an unofficial account status assistant. I can explain the status recorded by this service and "
        "what it means. Send /start to begin.",
        "project-owned",
    ),
    BaselineContent(
        "message.status_unavailable",
        "message",
        "I can’t check your account status right now. Please try again later.",
        "project-owned",
    ),
    BaselineContent("button.unrestricted.thanks", "button", "Cool, thanks", "exact-current"),
    BaselineContent("button.unrestricted.non_contacts", "button", "But I can’t message non-contacts!", "exact-current"),
    BaselineContent("button.recent.yes", "button", "Yes", "exact-current"),
    BaselineContent("button.recent.no", "button", "No", "exact-current"),
    BaselineContent("button.limited.ok", "button", "OK", "unverified"),
    BaselineContent("button.limited.why", "button", "Why was I reported?", "exact-history"),
    BaselineContent("button.limited.release", "button", "I was wrong, please release me now", "unverified"),
    BaselineContent("button.why.understand", "button", "I understand, thanks", "unverified"),
    BaselineContent("button.why.more", "button", "Tell me more", "exact-history"),
)


REFERENCE_BY_KEY = {item.key: item for item in CONTENTS}

KEYBOARD_LAYOUTS: dict[str, tuple[tuple[str, ...], ...]] = {
    "keyboard.unrestricted": (
        ("button.unrestricted.thanks",),
        ("button.unrestricted.non_contacts",),
    ),
    "keyboard.recent": (("button.recent.yes", "button.recent.no"),),
    "keyboard.limited": (
        ("button.limited.ok",),
        ("button.limited.why",),
        ("button.limited.release",),
    ),
    "keyboard.why": (("button.why.understand",), ("button.why.more",)),
}
