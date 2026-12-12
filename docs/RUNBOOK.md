# Chatter runbook

Operational steps for the launch slice. This file is for the person on call, not
for end users. It assumes the canonical repo (`D:\JAYANTHCHAT\chatter2` locally)
and the Docker Compose stack.

For local development startup, the two-browser test walkthrough, the local
moderation login and reset/stop steps, see
[`LOCAL_GUIDE.md`](LOCAL_GUIDE.md).

The product invariants still apply during an incident: never disable the 18+
gate, consent, report/block, or the one-tap safety actions. Prefer turning off a
feature surface with a kill switch over weakening safety.

---

## 1. Production shape

```
Browser --HTTPS--> reverse proxy --HTTP--> api:8000
                         |                    |
                         |                    +-- postgres:5432 (private)
                         +-- WebSocket upgrade +-- redis:6379 (private)
```

- TLS terminates at the reverse proxy (nginx, Caddy, Cloudflare Tunnel, or a
  managed load balancer). The API itself is bound to `127.0.0.1:8002` in the
  Compose template.
- The proxy must pass `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, and the
  WebSocket `Upgrade`/`Connection` headers. `TRUST_PROXY_HEADERS=true` is only
  safe behind a proxy you control; never expose the API directly with it on.
- Postgres and Redis are not published on a public interface in production.
- One API process is enough for the campus/city launch. Cross-instance realtime
  already works through Redis pub/sub when a second process is added later.

### Required production settings

Start from `.env.example`, then set real values in an untracked `.env`:

| Setting | Why |
|---|---|
| `APP_ENV=production` | Enables the fail-closed startup guard. |
| `APP_BASE_URL=https://chat.example.com` | Must be HTTPS. |
| `CORS_ORIGINS` / `WS_ALLOWED_ORIGINS` | Exact HTTPS origin(s); no localhost. |
| `SESSION_COOKIE_SECURE=true` | Session cookies are HTTPS-only. |
| `POSTGRES_PASSWORD` | Long random value; also used by Compose. |
| `TURNSTILE_ENABLED=true` | Bot check at session creation. |
| `TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY` | Public site key and server secret. |
| `MODERATION_ADMIN_TOKEN` | Long random password for the internal dashboard. |
| `METRICS_TOKEN` | Bearer token for `/metrics`; use one even behind a firewall. |
| `SENTRY_DSN` | Optional. Leave empty unless `sentry-sdk` is installed and approved. |

The API refuses to start in production if the cookie is insecure, the base URL
is not HTTPS, an origin contains localhost, Turnstile is disabled or missing a
key, or the moderation token is empty. Read the startup error; it names every
missing setting at once.

For a local all-in-one container demo, set `APP_ENV=development` and copy the
local `.env.example` values instead. That path is not the production template.

---

## 2. Deploy and verify

```powershell
cd D:\JAYANTHCHAT\chatter2
Copy-Item .env.example .env   # first time; then edit .env
docker compose up -d --build
docker compose ps
```

The API image runs `alembic upgrade head` and `python -m scripts.seed_legal
--if-missing` before starting uvicorn. Wait for the health check, then verify:

```powershell
Invoke-RestMethod http://localhost:8002/health/live
Invoke-RestMethod http://localhost:8002/health/ready
Invoke-RestMethod http://localhost:8002/status
Invoke-RestMethod http://localhost:8002/v1/config
```

Expected: `/health/live` is always `200`; `/health/ready` is `200` only when
Postgres and Redis answer; `/status` returns `status: ok`; `/v1/config` exposes
only feature flags, the public Turnstile site key, the legal version, and server
time. It must never contain a secret.

Open the site in two isolated browser profiles (or one normal and one private
window), match, send a message, play Connect 4 or Tic Tac Toe, report/block, and
confirm the other side receives neutral ending copy. The automated version is
`frontend/npm run test:e2e` (see §8).

### Rollback a release

Compose keeps the previous image only if it was tagged. For the current
single-image flow, roll back by checking out the last known-good commit,
rebuilding, and running migrations down only if the release added one:

```powershell
git log --oneline -5
git checkout <last-good-commit>
docker compose up -d --build
```

Alembic downgrades are written for every migration, but a database restore is
safer than a downgrade once real reports or messages exist. See §7.

---

## 3. Moderation dashboard

URL: `https://chat.example.com/internal/moderation`

- HTTP Basic auth. The username can be anything; the password is
  `MODERATION_ADMIN_TOKEN`. An empty token disables the route entirely (`404`).
- The queue lists open reports with the evidence snapshot (participants, match,
  message excerpt) and lets a moderator mark `reviewed` / `dismissed` and
  optionally ban the reported session. A ban ends an active match and closes the
  banned socket.
- State-changing calls use a double-submit CSRF cookie plus the
  `x-moderation-csrf` header. Keep the dashboard same-origin; do not rewrite it
  to another host.
- The dashboard is intentionally absent from the public OpenAPI schema and
  sends `noindex, nofollow` plus a strict CSP. Still restrict it at the proxy:
  allowlist the moderator IP/VPN, or put it behind Cloudflare Access. Basic auth
  alone is not a replacement for network restriction.
- Every decision writes an audit row (`moderation_actions`). Never edit reports
  or evidence directly in the database during normal operation.

### CLI fallback

The CLI is for a host with the same environment as the API, not for a browser:

```powershell
cd backend
..\venv\Scripts\python.exe -m scripts.moderation list --status open --limit 50
..\venv\Scripts\python.exe -m scripts.moderation resolve <report-id> --reviewed
..\venv\Scripts\python.exe -m scripts.moderation resolve <report-id> --dismissed --ban
..\venv\Scripts\python.exe -m scripts.moderation ban <session-id>
```

Resolving is a human decision. The service never auto-resolves a report.

### Kill switches

These are environment flags, applied at process start. Safety actions still work
when a surface is off.

| Flag | Off means |
|---|---|
| `FEATURE_CHAT_ENABLED=false` | New chat work is refused; active safety actions still work. |
| `FEATURE_MATCHING_ENABLED=false` | Queue joins stop; the lobby says matching is paused. |
| `FEATURE_CONNECTIONS_ENABLED=false` | Keep/ring actions stop; existing safety still works. |
| `FEATURE_GAMES_ENABLED=false` | Invite/accept/move stop; the conversation is untouched. |

Apply a switch by editing `.env` and recreating the API container:

```powershell
docker compose up -d api
```

This is deliberate: there is no public admin endpoint that can toggle a flag.

---

## 4. Observability and uptime

| Surface | Purpose | Access |
|---|---|---|
| `/health/live` | Process is up. Never checks dependencies. | Public |
| `/health/ready` | Postgres + Redis answer. `503` when not. | Public |
| `/status` | Status-page friendly summary: version, uptime, dependency state, feature flags. | Public |
| `/metrics` | Prometheus text exposition. | Bearer `METRICS_TOKEN`; `404` without it or when disabled |
| Logs | One JSON object per application log line on stdout. | Host / log driver |

Poll `/status` (not `/health/ready`) from an external uptime monitor. Point
Prometheus at `/metrics` with:

```yaml
scrape_configs:
  - job_name: chatter
    authorization:
      credentials: <METRICS_TOKEN>
    static_configs:
      - targets: ["chat.example.com"]
```

Useful series include `chatter_ws_connections_local`, `chatter_queue_depth`,
`chatter_http_requests_total`, `chatter_http_request_seconds`,
`chatter_http_errors_total`, and `chatter_process_uptime_seconds`.
`chatter_queue_depth: -1` means the gauge could not read Redis; it is not a real
queue depth.

### Sentry (optional)

`SENTRY_DSN` is read only when set. The SDK is imported lazily, so local/test
runs do not need it. Enabling it in production requires installing and pinning
`sentry-sdk` in `backend/requirements.txt`; that is a dependency decision, not a
default. Until then, leave `SENTRY_DSN` empty.

---

## 5. Daily retention

Retention is enforced by the API's maintenance loop, once per UTC day after
`RETENTION_SWEEP_HOUR_UTC` (default `03`). A Redis key
(`chatter:retention:<date>`) ensures one run per day even with several workers.
The database work is one transaction; Redis presence and queue keys expire on
their own.

```text
MATCH_RETENTION_DAYS=30     ended matches + messages
REPORT_RETENTION_DAYS=180   moderation reports (evidence snapshots included)
SESSION_RETENTION_DAYS=30   ended/expired anonymous sessions
SPARK_TTL_DAYS=7            mutual Spark offers
```

Manual run or dry run (safe on production):

```powershell
cd backend
..\venv\Scripts\python.exe -m scripts.retention --dry-run
..\venv\Scripts\python.exe -m scripts.retention
```

The dry run deletes inside the transaction, prints counts, then rolls back.
Check the API logs for `daily retention complete` and the counts after the
sweep hour. If the API was down at the sweep hour, the next maintenance tick
after the hour still claims the day.

---

## 6. Backup

Postgres is the only state that must be backed up. Redis holds queue position,
presence, rate-limit counters, and the once-per-day retention claim; losing it
costs seconds of queue state, not user data.

```powershell
cd D:\JAYANTHCHAT\chatter2
.\ops\backup.ps1
.\ops\backup.ps1 -OutDir D:\backups\chatter -Keep 30
```

The script uses `pg_dump --format=custom`, verifies the archive with
`pg_restore --list`, copies it to the host, prints the SHA-256, and keeps the
newest `-Keep` files (default 14). Defaults: container `chatter2-postgres-1`,
user `chatter`, database `chatter2`, output `backups/` (git-ignored).

Run it daily from the host scheduler (Task Scheduler or cron), and copy the dump
off the host. A backup on the same disk is not a backup.

---

## 7. Restore

### 7.1 Drill (always safe)

```powershell
.\ops\restore-drill.ps1
.\ops\restore-drill.ps1 -BackupPath .\backups\chatter2-20261211T030000Z.dump
.\ops\restore-drill.ps1 -KeepDrill   # inspect chatter2_restore_drill afterwards
```

The drill restores into `chatter2_restore_drill`, never the live database,
checks the Alembic version and current legal policies, prints row counts, and
drops the scratch database unless `-KeepDrill` is set.

### 7.2 Real restore

Only after stopping writers:

```powershell
cd D:\JAYANTHCHAT\chatter2
docker compose stop api

# Copy the chosen dump into the container.
docker cp .\backups\<file>.dump chatter2-postgres-1:/tmp/restore.dump

# Drop and recreate the live database. This is the destructive step.
docker exec chatter2-postgres-1 psql -U chatter -d postgres -v ON_ERROR_STOP=1 `
  -c "DROP DATABASE chatter2 WITH (FORCE);"
docker exec chatter2-postgres-1 psql -U chatter -d postgres -v ON_ERROR_STOP=1 `
  -c "CREATE DATABASE chatter2 OWNER chatter;"
docker exec chatter2-postgres-1 pg_restore -U chatter -d chatter2 `
  --no-owner --no-privileges --exit-on-error /tmp/restore.dump

docker compose start api
```

Then verify `/health/ready`, `/status`, and the row counts from the drill query.
Clients reconnect automatically; a restore loses the short disconnect grace and
the queue, which is acceptable. Do not restore over a live database, and do not
run a migration downgrade after a restore unless the dump is older than the
code and you have read the migration.

---

## 8. Two-browser end-to-end test

Prerequisites: Docker Postgres (`5434`) and Redis (`6380`), backend dependencies
in `../venv`, and frontend dependencies installed.

```powershell
cd frontend
npm run test:e2e:install   # first time: Chromium only
npm run test:e2e
```

The test starts a disposable API (`scripts/e2e_server.py`) on `8015` with a
throwaway `chatter2_e2e` database and Redis db 13, plus Vite on `5174`. Two
isolated browser contexts match, chat, play Connect 4 and Tic Tac Toe, report,
and end. The launcher drops and recreates its database on every run, so it
cannot leak state into development. Set `CHATTER_PYTHON` if the interpreter is not
`repo/venv/Scripts/python.exe` (Linux CI uses `CHATTER_PYTHON=python`).

CI is configured to run the same test on Ubuntu Chromium. If Chromium cannot be
installed, say so explicitly; do not claim the E2E passed.

---

## 9. Load test and measured breaking point

The load test is deliberately local and disposable. Never point it at
production.

1. Start the disposable API used by the browser test (or an equivalent
   development server) with `TRUST_PROXY_HEADERS=true` so each simulated person
   gets a distinct session-create identity:

   ```powershell
   cd backend
   ..\venv\Scripts\python.exe -m scripts.e2e_server
   ```

2. In another terminal, escalate pairs. One pair = two sessions, two sockets,
   one queue match, and three messages:

   ```powershell
   ..\venv\Scripts\python.exe -m scripts.load_ws --pairs 100 --messages 3 `
     --base-url http://127.0.0.1:8015
   ```

3. Repeat with 200, 250, 300, and 400 pairs. Stop at the first failure or when
   message p95 exceeds the budget (5 s match / 250 ms message on one local API).
   Record pairs, sockets, match success, message success, p50/p95, elapsed time,
   and the machine.

**Measured 2026-12-11** on one Windows laptop (HP Victus, 8 GB RAM, Docker
Desktop Postgres 16 + Redis 7, one uvicorn API started by `e2e_server.py`,
`TRUST_PROXY_HEADERS=true`):

| Pairs | Sockets | Result |
|---:|---:|---|
| 200 | 400 | Passed |
| 250 | 500 | Passed |
| 300 | 600 | Failed: setup `ConnectTimeout`; 560/600 sockets connected |
| 400 | 800 | Failed: 71 setup failures; 658/800 sockets connected |

The local breaking point is therefore **between 250 and 300 pairs (500–600
concurrent sockets)** for this machine and one API process. That is a
development-laptop number, not a production capacity promise. Re-run on the
deploy host with the real reverse proxy before quoting a limit; the cheap tier
target is ~100–300 concurrent sockets, which this run clears.

---

## 10. Campus/city launch seed

This is an operational checklist, not a data-import feature. Never create fake
users, bots, or synthetic matches to make the queue look full; that violates the
product invariant and is visible to users.

1. Pick **one city and 2–3 campuses**. Do not open a public link everywhere.
2. Recruit **50+ real invited people** before the public link, spread across the
   campuses and both sides of the gender preference. Ambassadors and student
   groups are the intended channel.
3. Seed the first sessions by hand (real people, their own names) and stagger
   invites so the queue has people at the same hours. There is no `campus`
   column yet; the launch is positioned by copy and community, not by stored
   exact location.
4. Watch the first week: match rate, median wait, report rate, block rate, and
   how many first chats reach five messages. If the queue is empty, say the wait
   is honest and short; do not backfill with fake supply.
5. Expand only after local density works. Coarse city/campus pools are a later
   feature, never GPS or exact location.

---

## 11. Incident checklist

1. Check `/status`, `/health/ready`, and the API logs. A `degraded` status means
   Postgres or Redis is down; fix the dependency before restarting the API.
2. If a feature is being abused, turn off its kill switch (§3). Keep
   report/block and existing rooms working.
3. If reports are spiking, open the moderation dashboard, work the open queue,
   and ban confirmed abusers. Record decisions in the audit trail.
4. If the database is unhealthy, stop the API before any restore. Do not let
   writers race a restore.
5. After recovery, run the restore drill or a backup check, confirm retention
   runs, and write down what changed. Update `docs/STATUS.md` and
   `../HANDOFF.md` if the incident changed configuration or behavior.
