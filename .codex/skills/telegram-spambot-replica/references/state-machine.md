# Observed State Machine

## Contents

1. Evidence levels
2. Keyboard model
3. States and transitions
4. Exact reply constants
5. Unverified branches
6. Acceptance matrix

## Evidence Levels

- `exact-current`: triggered against `@SpamBot` on 2026-07-23 and captured directly.
- `exact-history`: present in the account's Telegram history with message IDs and timestamps.
- `unverified`: button text was observed, but its valid-state response was not captured.
- `project-owned`: behavior created for this independent bot and not attributed to Telegram.

## Keyboard Model

All observed controls are Telegram reply-keyboard buttons. They have no URL and no callback data. Activating a button sends its visible text as a normal outgoing message.

Keyboard layouts:

```text
UNRESTRICTED_KEYBOARD
[ Cool, thanks ]
[ But I can’t message non-contacts! ]

RECENTLY_LIMITED_KEYBOARD
[ Yes ] [ No ]

LIMITED_KEYBOARD
[ OK ]
[ Why was I reported? ]
[ I was wrong, please release me now ]

WHY_REPORTED_KEYBOARD
[ I understand, thanks ]
[ Tell me more ]
```

## States And Transitions

| Current state | Input | Next state | Reply | Keyboard | Evidence |
| --- | --- | --- | --- | --- | --- |
| any | `/start`, status unrestricted | `unrestricted` | `UNRESTRICTED_TEXT` | `UNRESTRICTED_KEYBOARD` | exact-current |
| `unrestricted` | `Cool, thanks` | `terminal` | `THANKS_TEXT` | remove | exact-current |
| `unrestricted` | `But I can’t message non-contacts!` | `recently_limited_question` | `RECENTLY_LIMITED_QUESTION_TEXT` | `RECENTLY_LIMITED_KEYBOARD` | exact-current |
| `recently_limited_question` | `Yes` | `terminal` | `RECENTLY_LIMITED_YES_TEXT` | remove | exact-current |
| `recently_limited_question` | `No` | `terminal` | `RECENTLY_LIMITED_NO_TEXT` | remove | exact-current |
| any | `/start`, status limited | `limited` | `LIMITED_TEXT` | `LIMITED_KEYBOARD` | exact-history |
| `limited` | `Why was I reported?` | `why_reported` | `WHY_REPORTED_TEXT` | `WHY_REPORTED_KEYBOARD` | exact-history |
| `why_reported` | `Tell me more` | `terminal` | `TELL_ME_MORE_TEXT` | remove | exact-history |
| `limited` | `OK` | project decision | unknown | unknown | unverified |
| `limited` | `I was wrong, please release me now` | project decision | unknown | unknown | unverified |
| `why_reported` | `I understand, thanks` | project decision | unknown | unknown | unverified |
| any | text invalid for current state | `terminal` | `GENERIC_INTRO_TEXT` | remove | exact-current |

The restriction status provider, not conversation state, chooses the `/start` branch. Supported project statuses should be `unrestricted`, `limited_until`, and `unknown`.

## Exact Reply Constants

### `UNRESTRICTED_TEXT`

```text
Good news, no limits are currently applied to your account. You’re free as a bird!
```

### `THANKS_TEXT`

```text
No problem. Send /start if you need me again.
```

### `RECENTLY_LIMITED_QUESTION_TEXT`

```text
Has your account been limited recently?
```

### `RECENTLY_LIMITED_YES_TEXT`

```text
Sometimes the limitations have after-effects that can last up to 24 hours. Please try again tomorrow!

It is also possible that you did too many similar actions at once — such limits are temporary and will soon be removed automatically. Please try later or subscribe to Telegram Premium to get less strict limits.
```

### `RECENTLY_LIMITED_NO_TEXT`

```text
It is possible that you did too many similar actions at once — such limits are temporary and will soon be removed automatically. Please try later or subscribe to Telegram Premium to get less strict limits.
```

### `LIMITED_TEXT`

Substitute `{display_name}` and `{limited_until_utc}` from trusted application data.

```text
Dear {display_name},
I’m afraid some Telegram users found your messages annoying and forwarded them to our team of moderators for inspection. The moderators have confirmed the report and your account is now limited until {limited_until_utc}.

While the account is limited, you will not be able to do certain things on Telegram, like writing to strangers who haven’t contacted you first or adding them to groups and channels.

Your account will be automatically released on {limited_until_utc}. Please note, that if you keep doing what got you limited and users report you again, the limitations will last longer next time.
```

Observed timestamp format: `5 Feb 2026, 04:21 UTC`.

### `WHY_REPORTED_TEXT`

```text
People usually don’t like it when strangers contact them — so they will report you if they find your messages annoying. And if our moderators confirm the report, your account will be limited. Please only contact people if you're sure that they are expecting messages from you.
```

### `TELL_ME_MORE_TEXT`

```text
It really doesn‘t matter what you send, as long as the receivers find it unwelcome. It could have been a photo, an invite link or a chain letter. Please only send messages when you are sure people won’t mind getting them.

As a general rule, people don’t like receiving unsolicited advertisements, links, invite links to groups or channels, random photos and, above all, anything related to commerce or promotion of any kind.

Our moderators check all reports, so if you send annoying content to strangers you will be blocked.
```

### `GENERIC_INTRO_TEXT`

For strict transcript parity testing only:

```text
Hello! I’m Telegram’s official Spam Info Bot. I can help you find out if your account was limited. I’ll also explain why this happens and what you can do to regain the full functionality. Send /start to launch me.
```

Production deployments of an independent bot must replace “Telegram’s official” with truthful project-owned identification.

## Unverified Branches

Do not infer valid-state behavior for these observed buttons:

- `OK`
- `I was wrong, please release me now`
- `I understand, thanks`

Sending those labels while the observed account was unrestricted returned `GENERIC_INTRO_TEXT`. That proves only invalid-state fallback behavior, not their behavior in the limited flow.

## Acceptance Matrix

For each implemented transition, assert:

1. Exact outgoing text, including Unicode punctuation and blank lines.
2. Next conversation state.
3. Keyboard rows and button order.
4. Keyboard removal for terminal responses.
5. No mutation of the restriction-status record from explanatory answers.
6. `/start` resets stale conversation state.
7. Invalid-state input returns the configured generic introduction.
