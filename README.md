# Chatter

Anonymous 18+ 1:1 chat with a warm, Jellykit-inspired interface. This is the canonical
product repo. Product and engineering plan: [`../blueprint`](../blueprint).

**Start the app (quick card):** [`docs/START.md`](docs/START.md).
**Status and next task:** [`docs/STATUS.md`](docs/STATUS.md) · [`../HANDOFF.md`](../HANDOFF.md).
**Operations:** [`docs/RUNBOOK.md`](docs/RUNBOOK.md).
**Local start and test guide:** [`docs/LOCAL_GUIDE.md`](docs/LOCAL_GUIDE.md).

---

## Quick start

### 1. Services

```powershell
docker compose up -d postgres redis
```

Postgres is exposed on `5434`, Redis on `6380`.

### 2. Backend

```powershell
cd backend
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m scripts.seed_legal
..\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8002
```

API: `http://localhost:8002` · Docs: `http://localhost:8002/docs` (non-production).

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Vite serves `http://localhost:5173` and proxies `/v1` to the API.

### Whole app in Docker

Copy `.env.example` to `.env` first (the Compose file requires
`POSTGRES_PASSWORD`), then:

```powershell
docker compose up -d --build
```

Open `http://localhost:8002`. The Compose file is the production-shaped stack; for
a local all-in-one run keep `APP_ENV=development` as it is in `.env.example`.
Production must set `APP_ENV=production` plus the Turnstile and moderation
values described in [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

---

## Verify

CI runs these on every push (`.github/workflows/ci.yml`). Local setup:

```powershell
cd backend
..\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
..\venv\Scripts\python.exe -m ruff check app tests
..\venv\Scripts\python.exe -m pytest -q

cd ..\frontend
npm run build
npm run test:e2e:install
npm run test:e2e
```

The full pytest and Playwright suites need Postgres and Redis. If they are unavailable, run the
unit tests and say which integration tests were skipped — never claim an unrun test passed.
Deploy, moderation, metrics, retention, backup/restore, and load-test steps live in
[`docs/RUNBOOK.md`](docs/RUNBOOK.md).

---

## Rules

- 18+ only. Never weaken the age gate, consent, report/block, or moderation.
- One feature per session; read files before editing.
- `api/routes → services → repositories → models`; no SQL/Redis in routers.
- Every endpoint: schema + test + docstring explaining *why*.
- Every WS event: update [`docs/PROTOCOL.md`](docs/PROTOCOL.md) first.
- Every schema change: Alembic migration.
- Cheap tier first; heavy features wait for revenue. See
  [`../blueprint/11-cost-tiers.md`](../blueprint/11-cost-tiers.md).

---

## Layout

```
backend/     FastAPI, SQLAlchemy, Redis, Alembic, tests
frontend/    React 19 + TypeScript + Vite
docs/        protocol and status
```

More detail in [`AGENTS.md`](AGENTS.md).
