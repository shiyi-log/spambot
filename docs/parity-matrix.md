# Parity Matrix

This matrix records the evidence boundary for the independent account status assistant. `exact-current` and `exact-history` refer to the captured transcript; `project-owned` is intentionally truthful copy for this project; `unverified` means the button was observed but its valid-state response was not captured.

| State / input | Stable key | Evidence | Implementation |
| --- | --- | --- | --- |
| `/start` unrestricted | `message.unrestricted` | exact-current | exact text and two-row keyboard |
| `Cool, thanks` | `message.thanks` | exact-current | terminal, keyboard removed |
| `But I can’t message non-contacts!` | `message.recently_limited_question` | exact-current | Yes/No same-row keyboard |
| `Yes` | `message.recently_limited_yes` | exact-current | terminal, keyboard removed |
| `No` | `message.recently_limited_no` | exact-current | terminal, keyboard removed |
| `/start` limited | `message.limited` | exact-history | trusted UTC deadline rendering |
| `Why was I reported?` | `message.why_reported` | exact-history | two-row follow-up keyboard |
| `Tell me more` | `message.tell_me_more` | exact-history | terminal, keyboard removed |
| `OK` | `button.limited.ok` | unverified | label retained; project fallback until captured |
| `I was wrong, please release me now` | `button.limited.release` | unverified | label retained; project fallback until captured |
| `I understand, thanks` | `button.why.understand` | unverified | label retained; project fallback until captured |
| invalid input | `message.generic_intro` | project-owned | keyboard removed and no cross-state routing |
| provider failure | `message.status_unavailable` | project-owned | no internal error details |

The reference baseline remains immutable in `app/messages/baseline.py`; administrators edit versioned active content through the API and management console.
