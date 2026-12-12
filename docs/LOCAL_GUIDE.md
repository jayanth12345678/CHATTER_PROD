# Chatter local start and test guide

End-to-end steps for running the real product on this Windows machine: start the
API, database, Redis and web app, open it in a browser, test every user flow
with two browsers, review a report in the moderation dashboard, run the
automated checks, reset local data, and stop everything.

This guide is for local development only. Production deployment, secrets,
TLS, backups and load testing live in [`RUNBOOK.md`](RUNBOOK.md).

Just need to get it running? The quick-start card is [`START.md`](START.md).

Last verified: 2026-12-11 on Windows with Python 3.13.9, Node 24, Docker 29.

---

## 1. What runs where

| Surface | URL | Notes |
|---|---|---|
| Web app | <http://localhost:5173> | Vite dev server; proxies `/v1`, `/health`, `/ws` to the API |
| API | <http://127.0.0.1:8002> | FastAPI |
| API docs | <http://127.0.0.1:8002/docs> | Development only |
| Readiness | <http://127.0.0.1:8002/health/ready> | Checks Postgres and Redis |
| Liveness | <http://127.0.0.1:8002/health/live> | Process only |
| Status summary | <http://127.0.0.1:8002/status> | Public JSON |
| Metrics | <http://127.0.0.1:8002/metrics> | Prometheus text; token-free locally |
| Public config | <http://127.0.0.1:8002/v1/config> | Feature flags, legal version |
| Moderation | <http://127.0.0.1:8002/internal/moderation> | Basic auth; see section 7 |
| Postgres | `127.0.0.1:5434` | Docker container |
| Redis | `127.0.0.1:6380` | Docker container |
| E2E API (only while tests run) | `127.0.0.1:8015` | Disposable `chatter2_e2e` database |
| E2E web (only while tests run) | `127.0.0.1:5174` | Disposable Vite server |

There is **no account and no password** for the product. Onboarding creates an
anonymous session in an `HttpOnly` cookie. The moderation dashboard is the only
Basic-auth surface.

---

## 2. Prerequisites

- Windows PowerShell
- Python 3.13
- Node.js 22 or newer
- Docker Desktop with Compose

The repository already contains a virtual environment at `venv\`. If it is
missing, create it once from the repo root:

```powershell
cd D:\JAYANTHCHAT\chatter2
py -3.13 -m venv venv
venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

Install frontend packages once (and again after `package-lock.json` changes):

```powershell
cd D:\JAYANTHCHAT\chatter2\frontend
npm install
npm run test:e2e:install    # downloads Chromium for Playwright
```

---

## 3. First-time setup

### 3.1 Environment file

The repo uses an untracked `.env` at the root.

- If `.env` already exists, **keep it**.
- If it does not exist, copy the example:

```powershell
cd D:\JAYANTHCHAT\chatter2
Copy-Item .env.example .env
```

Local values that matter:

```dotenv
APP_ENV=development
APP_BASE_URL=http://localhost:8002
DATABASE_URL=postgresql+asyncpg://chatter:<password>@localhost:5434/chatter2
REDIS_URL=redis://localhost:6380/0
SESSION_COOKIE_SECURE=false
TRUST_PROXY_HEADERS=false
```

If you copy `.env.example` after Postgres has already created its data volume,
keep the password identical to the one used when the volume was created. A
password change on an existing volume will fail authentication; reset the
volume only if you accept losing local data (section 11).

Add a local-only moderation password to `.env` so the operator dashboard can be
opened. Append:

```dotenv
# Local operator surface. Development only; never reuse in production.
MODERATION_ADMIN_TOKEN=local-moderation-dev
```

An empty token disables the route completely (it returns 404). Restart the API
after changing `.env`.

### 3.2 Start Postgres and Redis

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose up -d postgres redis
```

Check them:

```powershell
docker compose ps
```

Both should be `healthy`. Do not run `docker compose up -d api` for this local
flow; the API runs directly from the venv so code changes are immediate. If an
API container from an earlier session is holding port `8002`, stop it:

```powershell
docker compose stop api
```

### 3.3 Migrate and seed the legal documents

Run from `backend\`:

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m scripts.seed_legal --if-missing
```

`--if-missing` is idempotent: it adds the current Terms, Privacy, Guidelines and
Safety documents and never replaces newer ones.

The seed prints four `legal document published` lines at version `1.1.0` on a
fresh database.

---

## 4. Start the app

Use two terminals so each process keeps its own output.

**Terminal A — API**

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

Wait for:

```text
Application startup complete.
Uvicorn running on http://127.0.0.1:8002
```

**Terminal B — web**

```powershell
cd D:\JAYANTHCHAT\chatter2\frontend
npm run dev
```

Wait for:

```text
Local:   http://localhost:5173/
```

Open the app: **<http://localhost:5173>**

Keep both terminals open while testing. `Ctrl+C` in a terminal stops that
process.

---

## 5. Verify it is up

From any PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8002/health/ready
Invoke-RestMethod http://127.0.0.1:8002/v1/config
```

Expected readiness:

```json
{ "status": "ok", "database": "ok", "redis": "ok" }
```

Expected config (all flags on by default locally):

```json
{
  "features": { "chat": true, "matching": true, "connections": true, "games": true },
  "turnstile_required": false,
  "turnstile_site_key": null,
  "legal_version": "1.1.0"
}
```

If the JSON is returned through `http://localhost:5173/v1/config`, the Vite
proxy is working too.

---

## 6. Test the whole product with two browsers

The matchmaking queue is per deployment, so every browser session in the queue
can be paired. To act as two different people you need **two separate cookie
jars**.

Use either:

- one normal window + one **InPrivate / Incognito** window, or
- two different browsers.

Do **not** use two tabs in the same normal window: they share the session
cookie, so the newer socket replaces the older one instead of creating a second
person.

### 6.1 Onboard both people

In **Window A** and **Window B**:

1. Open <http://localhost:5173>.
2. Confirm the 18+ gate; it cannot be skipped.
3. Accept Terms, Privacy and Guidelines (version `1.1.0`).
4. Pick a display name or keep the generated one.
5. Choose interests, intent and mood.

Expected: you land in the chat/lobby with a session cookie, no email or
password ever requested.

### 6.2 Match and chat

1. Click **Start / Find someone** in Window A.
2. Click it in Window B.
3. Expected: both windows show the same match and partner after a short search.
4. Send messages in both directions.
5. Open the Conversation Deck (icebreakers) and insert a prompt.
6. Refresh one window while the chat is active.
   Expected: the match resumes from the durable state, not a new partner.

### 6.3 Play Connect 4 or Tic Tac Toe

1. Open the game control in the chat.
2. Send an invite from Window A.
3. Accept it in Window B.
4. Take turns clicking a column, or a square for Tic Tac Toe.
   Expected: the board is server-authoritative; the client never sends a board,
   an illegal column or taken square is rejected, and a turn has a 120-second
   deadline.
5. Finish the game (win or draw) or leave.
   Expected: the result is stored; leaving or ending the chat abandons the game.
   The invite expires after 60 seconds, and an expired board does not block a
   fresh invite.

### 6.4 Test the safety actions (one tap from an active chat)

1. In Window B, open the **options menu** in the chat header.
2. Choose **Report**, pick a category, optionally add a note, submit.
3. Choose **Block**.
   Expected: the match ends immediately for both sides, the block is stored, and
   the blocked pair cannot be re-matched.
4. Choose **End chat** in a fresh match.
   Expected: both sides return to the lobby; the game, if open, is abandoned.

Report, block and end are never hidden by a feature flag.

### 6.5 Post-chat rating and Spark (optional, needs thresholds)

A brand-new local session will usually **not** see the post-chat rating yet.
The server owns anti-abuse thresholds (defaults):

| Setting | Default |
|---|---|
| `VIBE_RATING_MIN_SECONDS` | 180 seconds in the chat |
| `VIBE_RATING_MIN_MESSAGES` | 5 messages |
| `VIBE_RATING_MIN_SESSION_AGE_SECONDS` | 3600 seconds since session creation |
| `VIBE_RATING_MIN_COMPLETED_MATCHES` | 3 completed matches |

To test the rating, stamps, Spark and saved connections quickly, add these to
`.env` and restart the API:

```dotenv
VIBE_RATING_MIN_SECONDS=0
VIBE_RATING_MIN_MESSAGES=1
VIBE_RATING_MIN_SESSION_AGE_SECONDS=0
VIBE_RATING_MIN_COMPLETED_MATCHES=0
```

Remove the overrides when you are done so local behavior matches production
again. Never set these values in production.

---

## 7. Moderation dashboard

URL: **<http://127.0.0.1:8002/internal/moderation>**

The Vite proxy does not forward `/internal`, so open the API port directly.

Credentials:

| Field | Value |
|---|---|
| Username | anything, for example `moderator` |
| Password | the value of `MODERATION_ADMIN_TOKEN` in `.env` |
| Local value used here | `local-moderation-dev` |

The browser will show the normal Basic-auth prompt.

What to check:

1. Submit a report from a chat (section 6.4).
2. Refresh the dashboard.
   Expected: the open report appears with category, note, both display names,
   and a frozen evidence snapshot of up to 20 recent messages.
3. Open the report and choose **Reviewed** or **Dismissed**, optionally with a
   note, and optionally **ban** the reported session.
4. Expected on ban: the session is marked banned, its active match ends, its
   live socket receives `session.banned`, and the queue updates.
5. Expected always: an append-only audit row is added. Re-opening the same
   report cannot resolve it twice (409).

Without `MODERATION_ADMIN_TOKEN` the route returns 404. With a wrong password it
returns 401. State-changing calls need the CSRF cookie set by the dashboard
page, so reload the page if you see a 403 about a stale form token.

---

## 8. Local differences from production

| Behavior | Local | Production |
|---|---|---|
| Turnstile bot check | Off, no widget | Required; startup fails without keys |
| Session cookie | `Secure=false` over HTTP | `Secure=true` over HTTPS |
| Moderation dashboard | Enabled by the local token | Enabled with a long random token |
| Metrics | Public on loopback | Token-protected |
| Origins | `http://localhost:5173` etc. | Exact HTTPS origins only |
| Vibe rating thresholds | Real defaults (or your local overrides) | Real defaults |
| Feature flags | All true | All true unless a kill switch is pulled |
| Users | Only the sessions you create | Real invited people; no fake users |

Feature flags can be flipped locally by adding any of these to `.env` and
restarting the API:

```dotenv
FEATURE_CHAT_ENABLED=true
FEATURE_MATCHING_ENABLED=true
FEATURE_CONNECTIONS_ENABLED=true
FEATURE_GAMES_ENABLED=true
```

`/v1/config` reflects the flags so the UI hides an action the server would
reject. End/report/block remain available even when a surface is paused.

---

## 9. Run the automated checks

### Backend lint and tests

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m ruff check app tests
..\venv\Scripts\python.exe -m pytest -q
```

The full suite needs the Docker Postgres and Redis from section 3.2. Last
verified local result: **109 passed** in about 97 seconds.

### Frontend build

```powershell
cd D:\JAYANTHCHAT\chatter2\frontend
npm run build
```

### Two-browser Playwright end-to-end test

Stop the normal dev servers first or leave them running; the test uses its own
disposable services:

- API on `127.0.0.1:8015`
- Vite on `127.0.0.1:5174`
- Postgres database `chatter2_e2e`
- Redis database `13`

Run:

```powershell
cd D:\JAYANTHCHAT\chatter2\frontend
npm run test:e2e
```

Expected: `1 passed`. The test drives two isolated browser contexts through
onboarding, matching, chat, Connect 4, report and end.

The runner deletes and recreates the disposable database each time, so it never
touches your normal local data. If it reports:

```text
http://127.0.0.1:8015/health/ready is already used
```

a previous test server is still alive. Find and stop it:

```powershell
Get-NetTCPConnection -LocalPort 8015 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

If Python is not at `venv\Scripts\python.exe`, point the runner at the right
interpreter with `CHATTER_PYTHON`. If the local Postgres password is not the
default `chatter_local_dev_2026`, also set `E2E_DATABASE_URL` (and
`E2E_REDIS_URL` if Redis is not on `6380`).

### Migration check

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m alembic check
```

Expected: `No new upgrade operations detected.` A SQLAlchemy warning about the
deliberate `matches` / `saved_connections` foreign-key cycle is known and does
not produce a migration diff.

---

## 10. Manual smoke test without a browser

This is optional; the two-browser flow in section 6 is the real test.

```powershell
cd D:\JAYANTHCHAT\chatter2
venv\Scripts\python.exe -c @"
import httpx
legal = httpx.get('http://127.0.0.1:5173/v1/legal').json()
print([doc['slug'] + '@' + doc['version'] for doc in legal['documents']])
"@
```

A successful app boot plus `health/ready` is already enough to prove the API,
Postgres and Redis are talking. The WebSocket upgrade is covered by the
Playwright test.

---

## 11. Reset local data

This destroys every local session, match, message, report and policy in the
Docker volume. It does not touch code, `.env`, or backups.

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose down -v
docker compose up -d postgres redis
```

Then repeat section 3.3:

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m scripts.seed_legal --if-missing
```

If you only want to clear one table, prefer writing a small SQL statement
against the `chatter2` database rather than dropping the volume. There is no
admin reset endpoint by design.

---

## 12. Stop everything

1. `Ctrl+C` in Terminal B (Vite) and Terminal A (API).
2. Stop the containers:

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose stop postgres redis
```

`stop` keeps the data. `down` removes the containers but keeps the named volume;
`down -v` removes the data as well.

If you started the API or web app as background processes and lost the terminal,
find the listeners and stop them:

```powershell
Get-NetTCPConnection -LocalPort 5173,8002 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

---

## 13. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `port 8002 already in use` | A Docker API container or an old uvicorn is running. `docker compose stop api`, or stop the process on 8002. |
| `port 5173 already in use` | Another Vite dev server is running. Stop it or run `npm run dev -- --port 5174`. |
| `/internal/moderation` returns **404** | `MODERATION_ADMIN_TOKEN` is empty or the API was not restarted after editing `.env`. |
| Dashboard returns **401** | Wrong password. Username does not matter; password must equal the token. |
| Dashboard returns **403** about a form token | Reload the page and retry; the CSRF cookie is set by the page response. |
| WebSocket closes immediately | Open the app through the same host you configured, keep `http://localhost:5173` in the address bar, and confirm both origins are in `CORS_ORIGINS` / `WS_ALLOWED_ORIGINS`. A proxy must forward the `Upgrade` and `Connection` headers. |
| Two tabs become the same person | Expected. Use a private window or a second browser; one socket per session. |
| Matching never finds the other window | Both sessions must finish onboarding and click Start. If the queue contains other sessions, they can match first. |
| Post-chat rating never appears | Anti-abuse thresholds are not met. See section 6.5 for local overrides. |
| `password authentication failed for user "chatter"` | `.env` password no longer matches the data volume. Restore the original password, or reset the volume (section 11). |
| Postgres/Redis are `unhealthy` | `docker compose logs postgres redis`; wait for startup, then `docker compose ps` again. |
| E2E says port 8015 is used | A previous Playwright server leaked. Stop the process on 8015 (section 9). |
| Changes to `.env` have no effect | Uvicorn loads settings at startup. Restart the API; Vite must also be restarted if you changed its proxy target. |
| `alembic check` warns about `matches` / `saved_connections` | Known deliberate FK cycle. It is not a failed check if it prints `No new upgrade operations detected.` |

---

## 14. Related documents

- [`docs/START.md`](START.md) — quick startup card.
- [`docs/STATUS.md`](STATUS.md) — what is shipped and what is next.
- [`docs/PROTOCOL.md`](PROTOCOL.md) — WebSocket events and payloads.
- [`docs/RUNBOOK.md`](RUNBOOK.md) — production deploy, moderation operations,
  observability, retention, backups, load test, campus/city seed.
- [`../HANDOFF.md`](../HANDOFF.md) — cross-repo handoff and remaining gaps.
