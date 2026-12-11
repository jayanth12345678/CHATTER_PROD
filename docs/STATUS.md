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
| Matching compatibility | ✅ v1 | 12-candidate FIFO window; weighted interests/intent/mood + wait bonus; human summary |
| Presence + disconnect grace | ✅ | 30s grace, partner-lost handling, replay |
| Report / block / evidence | ✅ | moderation repository, block-aware matching |
| Themes | ✅ | classic / christmas / midnight |
| Onboarding | ✅ | name + consent, suggestions, validation |
| Conversation Deck (icebreakers) | ✅ v1 | 36 curated prompts, 3 tones, session-required API, composer icon |
| Quiet chat screen | ✅ | one header, one menu, one composer; safety drawer closed by default |
| Interests / vibe / intent | ✅ v1 | 16 curated interests, 5 intents, 5 moods; onboarding step; in match intro |
| Gender preference + Safe Lane | ⬜ | design in blueprint 04 |
| Positive stamps + Spark | ⬜ | design in blueprint 04 |
| Saved connections + streaks | ⬜ | design in blueprint 04 |
| Games | ⬜ | Connect 4 first |
| Echoes wall | ⬜ | text + human review first |
| Photos / voice / video | ⬜ | deferred; needs moderation + cost tier |
| Payments / Pro | ⬜ | deferred until retention proof |
| CI | ✅ | lint, unit, migration check, full integration, frontend build |
| mypy / frontend tests | ⬜ | after the next feature slice |
| Object storage / worker / push | ⬜ | not needed for launch slice |

---

## Done this session — Matching compatibility v1

**Problem:** strict FIFO paired whoever clicked at the same second, ignoring the
curated vibe they had just chosen.

**What shipped:**

- `app/services/compatibility_service.py`: deterministic score from shared
  interests (2 each, max 4), same intent (2), same mood (1), and a capped wait
  bonus (up to 1 over 10 minutes). No gender, location, or popularity signals.
- Matchmaking now pops a short 12-candidate FIFO window, hard-filters each one
  through the existing safety checks, scores the survivors, and claims the best.
  Non-selected candidates are returned to their original queue positions.
- The match stores `compatibility_score` (debug only) and `match_summary` (one
  human sentence). `queue.matched`, `match.resumed`, and
  `hello.ack.active_match` gain an optional `context.summary`.
- Frontend shows the sentence as a single quiet line in the empty state, never a
  percentage.
- Tests: 6 pure scorer tests + a realtime test proving the summary is identical
  for both sides and survives resume.
- Migration: `20261211_8b1f0c2d4e6a_match_compatibility.py`.

**Verified (2026-12-11):** `ruff` clean, full backend suite **28 passed** against
real Postgres + Redis, `npm run build` passes.

---

## Done this session — Vibe onboarding v1

**Problem:** two strangers with no shared context spend the first minute on
“hey / hi / asl”. A small, curated vibe gives them a real first line without
creating a public profile.

**What shipped:**

- Backend `GET /v1/vibes` (public catalog, `no-store`) and optional vibe fields on
  `POST /v1/sessions`: 3–5 interests, one intent, one mood.
- Curated taxonomy only: 16 interest slugs, 5 intents, 5 moods, labels resolved on
  the server. No free text, no moderation surface, no extra table for intent/mood.
- `session_interests` table (`session_id`, `slug`, `position`) + Alembic migration;
  interests are deleted with the session.
- `GET /v1/sessions/me` returns the session’s own vibe; every `partner` object in
  `queue.matched`, `match.resumed`, and `hello.ack.active_match` carries the
  partner’s display-ready vibe. It is never searchable or public.
- Frontend onboarding now has a real “Your vibe” step with chips, a 3–5 counter,
  intent/mood pickers, and “Skip for now”. The chat empty state stays one line plus
  one “Need a first line?” button.
- Tests: 4 unit tests for the taxonomy/view mapping + 3 HTTP tests for the catalog,
  storage, and validation; a realtime test proves the vibe survives resume.

**Verified:** `ruff check app tests` clean; vibe + icebreaker unit tests pass.
Full integration suite needs Docker; run it before shipping the next slice.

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

1. Preferences: gender, looking-for, fallback, Safe Lane.
2. Positive stamps + Spark.
3. Connections + shared streak.
4. Games (Connect 4, This or That, Would You Rather).
5. Echoes wall (text, human review).
6. Theme Studio + PWA/push.

---

## Invariants

- 18+ only, always.
- Mutual consent for preferences, flirty content, photos, connections.
- No fake users/bots, no public star ratings, no exact location, no ads in chat.
- Cheap tier first; heavy features wait for revenue.
- Never claim a feature is verified when the test could not run.
