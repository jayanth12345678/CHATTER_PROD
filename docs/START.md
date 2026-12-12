# Chatter — start the app

The short version. For the full walkthrough (every screen, every check), see
[`LOCAL_GUIDE.md`](LOCAL_GUIDE.md). For production, see [`RUNBOOK.md`](RUNBOOK.md).

Last verified: 2026-12-11 · Windows PowerShell · Python 3.13 · Node 24 · Docker

---

## At a glance

| What | Where |
|---|---|
| App (open this) | <http://localhost:5173> |
| API | <http://127.0.0.1:8002> |
| API docs (dev only) | <http://127.0.0.1:8002/docs> |
| Readiness check | <http://127.0.0.1:8002/health/ready> |
| Moderation dashboard | <http://127.0.0.1:8002/internal/moderation> |
| Postgres / Redis | `127.0.0.1:5434` / `127.0.0.1:6380` |

You need **two terminals**: one for the API, one for the web app. Postgres and
Redis run in Docker in the background.

---

## First time only

Run these once from the repo root (`D:\JAYANTHCHAT\chatter2`).

```powershell
# 1. Python virtual environment (skip if venv\ already exists)
py -3.13 -m venv venv
venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt

# 2. Frontend packages
cd frontend
npm install
npm run test:e2e:install    # Chromium for the Playwright test
cd ..

# 3. Local settings (skip if .env already exists — keep the existing file)
Copy-Item .env.example .env
```

Add a local moderation password to `.env` (development only; never reuse it in
production):

```dotenv
MODERATION_ADMIN_TOKEN=local-moderation-dev
```

Restart the API after any `.env` change.

> If Postgres was created earlier, keep the same `POSTGRES_PASSWORD` in `.env`.
> Changing it on an existing data volume causes `password authentication failed`.

---

## Start it (3 steps)

### Step 1 — Start Postgres and Redis

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose up -d postgres redis
docker compose ps
```

Wait until both containers show `healthy`.

### Step 2 — Terminal A: API

```powershell
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m scripts.seed_legal --if-missing
..\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

Wait for:

```text
Application startup complete.
Uvicorn running on http://127.0.0.1:8002
```

`seed_legal --if-missing` is safe to run every time; it never overwrites newer
legal documents. On a fresh database it prints four `legal document published`
lines at version `1.1.0`.

### Step 3 — Terminal B: web app

```powershell
cd D:\JAYANTHCHAT\chatter2\frontend
npm run dev
```

Wait for:

```text
Local:   http://localhost:5173/
```

Open **<http://localhost:5173>** and finish onboarding (18+, guidelines, name,
interests, vibe).

---

## Check it is healthy

```powershell
Invoke-RestMethod http://127.0.0.1:8002/health/ready
Invoke-RestMethod http://127.0.0.1:8002/v1/config
```

Expected readiness:

```json
{ "status": "ok", "database": "ok", "redis": "ok" }
```

Expected config: `chat`, `matching`, `connections` and `games` are all `true`,
`turnstile_required` is `false` locally, and `legal_version` is `1.1.0`.

---

## Test with two people (2 minutes)

Two tabs in the same window share one cookie, so the second tab replaces the
first person's socket. Use **one normal window + one incognito window**, or two
browsers.

1. Onboard both windows, then click **Start / Find someone** in each.
2. Both should land in the same match. Send messages both ways.
3. Open the **game control** → invite → accept in the other window → play
   Connect 4 or Tic Tac Toe. Both boards are server-authoritative; turns time
   out after 120s.
4. Open the chat header **options menu** → **Report** then **Block**.
   Expected: the match ends for both, and the pair cannot be re-matched.
5. End a chat from the menu. Expected: both sides return to the lobby and any
   open game is abandoned.

Report, block and end chat are always one tap away and are never hidden by a
feature flag.

---

## Moderation dashboard

Open **<http://127.0.0.1:8002/internal/moderation>** (direct API port; the Vite
proxy does not forward `/internal`).

| Field | Value |
|---|---|
| Username | anything, e.g. `moderator` |
| Password | your `MODERATION_ADMIN_TOKEN` (local example: `local-moderation-dev`) |

Submit a report in chat, refresh the dashboard, open the report, and mark it
reviewed/dismissed — optionally banning the reported session. Every action adds
an audit row. With an empty token the route returns 404; a wrong password
returns 401.

---

## Stop everything

1. `Ctrl+C` in Terminal B (web), then Terminal A (API).
2. Stop the containers:

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose stop postgres redis
```

`stop` keeps your data. If a process was left running in the background:

```powershell
Get-NetTCPConnection -LocalPort 5173,8002 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

---

## When something is wrong

| Symptom | Fix |
|---|---|
| `port 8002 already in use` | Stop the old API: `docker compose stop api`, or kill the listener on 8002 (snippet above). |
| `port 5173 already in use` | Another Vite server is running. Stop it, or `npm run dev -- --port 5174`. |
| Postgres/Redis `unhealthy` | `docker compose logs postgres redis`, wait a few seconds, `docker compose ps` again. |
| `password authentication failed for user "chatter"` | `.env` no longer matches the existing data volume. Restore the original password, or reset local data below. |
| Moderation returns **404** | `MODERATION_ADMIN_TOKEN` is empty, or the API was not restarted after editing `.env`. |
| Moderation returns **401** | Wrong password. Username does not matter. |
| Moderation returns **403** | Stale CSRF form token. Reload the dashboard and retry. |
| Two tabs are the same person | Expected — one session, one socket. Use incognito or a second browser. |
| `.env` changes do nothing | Settings load at API startup. Restart uvicorn. |
| Post-chat rating/Spark never appears | Anti-abuse thresholds are not met. See `LOCAL_GUIDE.md` §6.5 for local overrides. |

Reset local data (destroys local sessions, matches, messages, reports — not code
or `.env`):

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose down -v
docker compose up -d postgres redis
cd backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m scripts.seed_legal --if-missing
```

---

## Run the checks

```powershell
# Backend (needs Postgres + Redis running)
cd D:\JAYANTHCHAT\chatter2\backend
..\venv\Scripts\python.exe -m ruff check app tests
..\venv\Scripts\python.exe -m pytest -q

# Frontend
cd ..\frontend
npm run build

# Two-browser Playwright (uses its own ports 8015/5174 and database)
npm run test:e2e
```

---

## Read next

- [`LOCAL_GUIDE.md`](LOCAL_GUIDE.md) — full local walkthrough, all surfaces, resets, troubleshooting.
- [`RUNBOOK.md`](RUNBOOK.md) — production deploy, TLS/proxy, kill switches, metrics, backups, load test.
- [`PROTOCOL.md`](PROTOCOL.md) — WebSocket events and payloads.
- [`STATUS.md`](STATUS.md) — what is shipped and what is next.
