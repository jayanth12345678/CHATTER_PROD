# Status — 2026-12-11

This is the repo-local “where am I / what is left” file. It is intentionally short.
The full plan lives in `../../blueprint/`. The cross-repo handoff is `../../HANDOFF.md`.

---

## Capability snapshot

| Area | State | Notes |
|---|---|---|
| 18+ gate + Terms/Privacy/Guidelines | ✅ | DB-driven versions, re-acceptance flow |
| Anonymous cookie session | ✅ | resume, rename, logout, IP rate limit |
| Realtime 1:1 chat | ✅ | WS envelope, ack, idempotent sends, typing |
| Matchmaking | ✅ | Redis FIFO, Postgres truth, cross-instance pub/sub |
| Presence + disconnect grace | ✅ | 30s grace, partner-lost handling, replay |
| Report / block / evidence | ✅ | moderation repository, block-aware matching |
| Themes | ✅ | classic / christmas / midnight |
| Onboarding | ✅ | name + consent, suggestions, validation |
| Conversation Deck (icebreakers) | ✅ v1 | 36 curated prompts, 3 tones, session-required API, composer icon |
| Quiet chat screen | ✅ | one header, one menu, one composer; safety drawer closed by default |
| Interests / vibe / intent | ⬜ | next product layer |
| Gender preference + Safe Lane | ⬜ | design in blueprint 04 |
| Positive stamps + Spark | ⬜ | design in blueprint 04 |
| Saved connections + streaks | ⬜ | design in blueprint 04 |
| Games | ⬜ | Connect 4 first |
| Echoes wall | ⬜ | text + human review first |
| Photos / voice / video | ⬜ | deferred; needs moderation + cost tier |
| Payments / Pro | ⬜ | deferred until retention proof |
| CI / mypy / frontend tests | ⬜ | high priority before Phase B |
| Object storage / worker / push | ⬜ | not needed for launch slice |

---

## Done this session — Conversation Deck v1

**Problem:** the first two minutes with a stranger are the hardest; the existing empty-state
prompts disappear after the first message.

**What shipped:**

- Backend `GET /v1/icebreakers` with `tone` (`cozy|playful|deep`) and `limit` (1–12).
- 36 curated prompts; stable per session per UTC day; no database writes.
- `app/services/icebreaker_service.py`, `app/api/routes/icebreakers.py`,
  schemas `IcebreakerPrompt` / `IcebreakerDeck`.
- Frontend `IcebreakerDeck` modal: tone tabs, skeleton, retry, focus-trapped modal;
  one sparkles icon in the composer and a single empty-state link.
- Prompt selection fills the composer; it never sends automatically (consent/control).
- Tests: 4 unit tests, 1 HTTP contract test (auth, stability, validation).

## Done this session — quiet chat screen

- Removed the duplicate top bar during chat, “Stranger” tag, separate End button, timestamps,
  keyboard hints, and the large four-prompt intro card.
- Chat is now one header, one options menu, one composer; safety opens as a drawer.
- Empty state is one line plus one “Need a first line?” button; typing is three dots.
- Report/block stay one tap away; the safety panel and all its content are unchanged.

**Verified (2026-12-11):** `ruff check app tests` clean; `npm run build` passes; the **full
backend suite passes (13 tests)** against real Postgres and Redis, including the new HTTP test.

---

## Next (in order)

1. Add CI: ruff + unit + build + integration job, migration check (remote push is done).
2. Vibe onboarding v1: interests, intent, mood; show in match intro.
3. Matching v1: weighted interest/intent compatibility over longest-wait.
4. Preferences: gender, looking-for, fallback, Safe Lane.
5. Positive stamps + Spark.
6. Connections + shared streak.
7. Games (Connect 4, This or That, Would You Rather).
8. Echoes wall (text, human review).
9. Theme Studio + PWA/push.

---

## Invariants

- 18+ only, always.
- Mutual consent for preferences, flirty content, photos, connections.
- No fake users/bots, no public star ratings, no exact location, no ads in chat.
- Cheap tier first; heavy features wait for revenue.
- Never claim a feature is verified when the test could not run.
