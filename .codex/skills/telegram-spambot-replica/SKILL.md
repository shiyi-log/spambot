---
name: telegram-spambot-replica
description: Reproduce, implement, review, or test a Telegram account-status assistant and its lightweight Vue management console, including exact replies, reply-keyboard layouts, state transitions, restriction-status providers, admin APIs, content publishing, transcript comparison, and parity reporting. Use for work in the spambot project involving bot flows, buttons, Telegram handlers, state machines, status administration, audit logs, frontend management pages, fixtures, or acceptance tests. Do not use it to impersonate Telegram's official bot or fabricate uncaptured behavior.
---

# Telegram SpamBot Replica

Build a clearly labeled independent account-status assistant from observed behavior. Preserve exact captured text and button layout where parity is required, but identify the bot as an unofficial reproduction in its profile and deployment documentation.

## Required References

Read [references/state-machine.md](references/state-machine.md) before changing handlers, reply text, keyboard layout, status logic, or tests. Treat it as the behavioral contract.

Read the project documents when planning broader work:

- `docs/product-spec.md` for scope and product behavior.
- `docs/implementation-guide.md` for architecture, persistence, security, and rollout.
- `docs/admin-frontend-selection.md` for the open-source frontend decision and page/API scope.
- `/Users/a399/Desktop/data/shop/docs/telegram-spambot-transcript.md` only when exact source evidence or message IDs are needed.

## Workflow

1. Inspect the existing project and identify its Telegram framework, runtime, and persistence conventions.
2. Map requested behavior to a state and transition in `references/state-machine.md`.
3. Keep account restriction status separate from conversation state. Obtain restriction status from a provider interface; never infer real Telegram enforcement from button choices.
4. Use Telegram reply keyboards. Button presses send their visible text; do not implement callback data for captured buttons.
5. Store captured English copy as an immutable reference baseline, while loading active reply and button text from versioned managed content. Do not silently rewrite the baseline.
6. Keep unverified limited-state branches explicitly marked `unverified`. Do not present invented text as official parity.
7. Add focused transition tests and a transcript-style end-to-end test for every changed branch.
8. Report which branches are exact, behaviorally equivalent, simulated, or still uncaptured.
9. Route admin mutations through authenticated APIs and domain services; do not let the frontend edit fixtures or database files directly.
10. Identify transitions with stable message and button keys. Never use editable display text as the durable state-machine identity.

## Behavioral Rules

- `/start` must reset conversation state and resolve the current restriction status.
- `unrestricted` starts with two vertically stacked buttons.
- The follow-up `Yes` and `No` buttons share one keyboard row.
- Terminal replies remove the keyboard.
- Text that is invalid for the current state returns the generic assistant introduction and removes the keyboard.
- A user's `Yes` or `No` answer changes only the explanatory reply, never the underlying restriction status.
- A limited-until timestamp must come from trusted application data and be formatted in UTC.
- Logs may include internal user IDs and transition names, but must not contain bot tokens, Telegram sessions, API hashes, phone numbers, or message contents unless an explicit debug mode is enabled for synthetic test data.
- Status edits, message-template edits, administrator changes, and runtime actions must create immutable audit records.
- All reply text and button labels must be editable in the management console, with draft, preview, publish, version history, and rollback.
- Validate button-label uniqueness within each state and locale.

## Parity Boundary

Known exact branches are `unrestricted`, `non_contacts_question`, `recently_limited_yes`, `recently_limited_no`, `limited_notice`, `why_reported`, and `tell_me_more`.

The observed transcript does not contain the limited-state results for `OK`, `I was wrong, please release me now`, or `I understand, thanks`. Keep these behind explicit project-owned copy or a clearly documented fallback until captured. Never claim exact parity for them.

## Definition Of Done

- The bot profile clearly says it is unofficial and does not use Telegram trademarks deceptively.
- All known transitions match the reference text and keyboard row structure.
- Invalid-state input is deterministic.
- Status-provider failures return a project-owned error message without leaking internals.
- Unit tests cover every transition and keyboard layout.
- Integration tests cover both unrestricted paths and all implemented limited paths.
- Admin permissions, content publishing, rollback, button routing, validation, audit logs, and the primary desktop/mobile workflows are tested.
- Documentation and the parity matrix are updated with evidence for any newly captured branch.
