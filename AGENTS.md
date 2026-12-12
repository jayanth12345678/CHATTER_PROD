# Project: Chatter (canonical repo)

Anonymous 18+ 1:1 chat with a Jellykit-inspired UI. This is the **canonical product repo**.
`reference/` is an architecture/protocol reference only; `chatter/` and `chatter_2/` are frozen.

Read `../HANDOFF.md` and `docs/STATUS.md` before changing anything.

## Strict priorities (read before changing anything)

1. **Safety never gets simplified away.** 18+ gate, consent trail, report/block, and moderation
   stay intact. Report and block must always be reachable in one tap from an active chat.
2. **The chat screen stays quiet.** One header, one options menu, one composer. Do not add
   repeated instructions, always-open side panels, or decorative cards in the message area.
   The composer is the focus; the safety panel is a closed drawer.
3. **One feature per session.** Test it end to end, update `../HANDOFF.md` and `docs/STATUS.md`,
   commit, and push to `origin` before starting the next one.
4. **Cost discipline:** the launch product must run on the cheap tier. Do not add RabbitMQ,
   object storage, voice/video, or paid APIs unless the feature is explicitly approved.
5. **No fake users, no pay-to-match, no ads in a 1:1 chat, no exact location.**
6. **Layering:** `api/routes → services → repositories → models`. No SQL/Redis/broker calls in
   routers. Decisions live in services; SQL lives in repositories.
7. **Every endpoint:** Pydantic schema, test, and a docstring explaining *why*.
8. **Every WS event:** update `docs/PROTOCOL.md` before code.
9. **Every schema change:** Alembic migration in `backend/alembic/versions`.
10. **No new dependencies without asking.** Pin versions in `backend/requirements.txt`.
11. **Secrets only in env.** Never commit `.env`; keep `.env.example` current.

## Remote

`origin` = `https://github.com/jayanth12345678/CHATTER_PROD.git` (branch `main`).

## Stack

FastAPI (async) · SQLAlchemy 2 · PostgreSQL 16 · Redis 7 · React 19 + TS + Vite.
No Tailwind in this tree; it uses a hand-written token/CSS system.

## Commands (from repo root)

```powershell
# backend
cd backend
..\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
..\venv\Scripts\python.exe -m ruff check app tests
..\venv\Scripts\python.exe -m pytest tests\test_icebreaker_service.py -q
..\venv\Scripts\python.exe -m pytest -q          # needs Postgres:5434 + Redis:6380

# frontend
cd frontend
npm run build
npm run dev

# services
docker compose up -d postgres redis
```

Definition of done: `ruff` clean, relevant tests pass, `npm run build` passes, docs/status
updated. If Docker is unavailable, state which integration tests were not run.
Quick startup card: `docs/START.md`. Full local walkthrough, two-browser test,
moderation login and reset/stop steps: `docs/LOCAL_GUIDE.md`.

## Layout

```
backend/app/
  api/routes/     thin HTTP + WS endpoints
  api/deps.py     cookie session dependency
  services/       business decisions, orchestration
  repositories/   all SQL
  models/         SQLAlchemy tables, enums
  realtime/       envelope, connection manager, hub, channels
  schemas/        Pydantic contracts
  db/             engine, Redis, declarative base
  core/           security, errors, logging, middleware
frontend/src/
  pages/          route-level screens
  components/     reusable UI and chat components
  state/          session, theme, toast contexts
  hooks/          socket and UI hooks
  lib/            API client, types, copy, formatting
  styles/         tokens + component CSS
docs/             PROTOCOL.md, STATUS.md
```

## Current product state

Done: consent/legal, anonymous session, realtime chat, matchmaking, presence, reconnect,
reports/blocks, themes, onboarding, Conversation Deck icebreakers, vibe/interest
onboarding, matching compatibility, gender preference + safe lane, positive stamps/Spark,
connections/streaks, Connect 4, Tic Tac Toe, moderation dashboard, Turnstile, kill switches,
observability, backups/restore, two-browser E2E, daily retention.

Next: campus/city launch seed, Echoes wall, Theme Studio/PWA/push. Do not start Pro,
photos, voice, payments, age assurance, or the privacy center until retention and
moderation are proven with real cohort data. Operations live in `docs/RUNBOOK.md`.

See `../blueprint/10-roadmap.md` for phases and `../blueprint/11-cost-tiers.md` for what may
be deployed before revenue.

## Working with an LLM

- Start by reading `../HANDOFF.md`, this file, and `docs/STATUS.md`.
- Pick one item from the "next" list. Do not batch unrelated work.
- Prefer editing existing patterns over introducing new abstractions.
- Write the test with the feature; run what the environment allows.
- Update `docs/STATUS.md` and `../HANDOFF.md` when you finish.
