# 01 — Codebase audit

**Scope:** `chatter/`, `chatter2/`, `chatter_2/`, `reference/`.
**Date:** 2026-12-11.
**Method:** read every source file in `reference/`; read the docs, entry points, models, services,
repositories, routers, realtime code, frontend structure and tests in the other copies; ran
file/test counts and checked git state. No code was modified.

---

## 1. The headline

There are **four copies of the same product in different states**. This is the single biggest
engineering risk in the project. It is not a feature gap; it is a *source-of-truth* gap.

If we add the new features on top of four divergent trees, we will get:

- the same bug fixed in one copy and reintroduced in another;
- protocol tables that disagree;
- two frontends with different tokens and component names;
- migrations that cannot be replayed;
- no reliable CI because there is no single repo to run it on.

**Decision one is to pick one canonical repo and archive the rest.**

**Resolved 2026-12-11:** `chatter2/` is the canonical product repo. It is the only copy with a
working end-to-end product. `reference/` remains the architecture and protocol reference; its
layering is ported into `chatter2` incrementally, one touched file at a time. `chatter/` and
`chatter_2/` are frozen.

---

## 2. Copy-by-copy inventory

### `reference/`

| Area | State |
|---|---|
| Git | **Not a git repo.** No history, no remote, no rollback. |
| Backend | FastAPI app, settings, structured logging, request IDs, AppError contract, health live/ready, sessions create/resume/end |
| Layering | Clean: router → service → repository; typed; docstrings explain *why* |
| Data | `consents`, `anonymous_sessions`; hand-written Alembic `0001`; SQLite test DB |
| Security | HttpOnly cookie, SHA-256 token hash, daily HMAC IP hash, rate limiter (memory/Redis), consent version check |
| Realtime | Envelope + `EventType` only; no WS endpoint, no connection manager |
| Frontend | React 19 + Vite + Tailwind 4; one terms-gate screen; tokens.css; no router, no chat |
| Tests | **13 tests** (envelope 3, health 2, schema 2, sessions 6); ruff/mypy/pytest configured |
| Docs | Excellent: architecture, protocol, schema, blocks, ADRs, learn notes, prompts |
| Gaps | No git; no WS; no matching; no DB tables beyond block 1; no frontend chat; no CI workflow in the reference tree (there is a `ci.yml` but it assumes a repo) |

**Verdict:** best foundation. The docs and layering are exactly the "production-shaped" quality
the project needs. It is deliberately incomplete.

### `chatter/`

| Area | State |
|---|---|
| Git | Real repo, commits including "Add WebSocket chat lifecycle controls", "Add WebSocket matchmaking and room management" |
| Backend | REST sessions + Redis + WS chat + connection manager + matchmaking manager + match coordinator + message handler + room manager |
| Tests | 8 (7 sessions, 1 Redis contract) |
| Frontend | None |
| Docs | `PROJECT_CONTEXT.md`, `ROADMAP.md`, `PROTOCOL.md`; says `reference/` is a read-only pattern library |
| Risks | Different layering (`api/routes`, `db`, `services`), no Alembic in this copy, no CI shown, `architecture/` is a set of PNG diagrams rather than text |

**Verdict:** useful realtime reference, but it is a separate implementation. Port the working WS
flow and tests into the canonical repo rather than maintaining this tree.

### `chatter2/`

| Area | State |
|---|---|
| Git | One commit: "Initial Chatter MVP application" |
| Backend | Full MVP: realtime hub, channels, connection, envelope, chat service, matchmaking, presence, disconnect grace, legal service, moderation repository, retention, rate limit, session service |
| Frontend | Polished React app: landing, onboarding, chat, theme switcher, report dialog, legal pages, snow, stats, radar, presence, confirm dialogs; CSS token system; DM Sans/Fraunces/IBM Plex Mono |
| Tests | 7 (4 HTTP + 3 realtime) |
| Docs | `PROTOCOL.md` only; no feature roadmap |
| Risks | Different conventions and dependencies; no clean service/repository split in every area; tests are thinner relative to feature surface; `.env` exists locally (not tracked) |

**Verdict:** the best **product/UI reference**. It already looks closer to a real consumer app
than the other copies. Port the visual language, onboarding, chat states, and realtime behaviour
into the canonical repo; do not keep two frontends.

### `chatter_2/`

| Area | State |
|---|---|
| Git | Repo with no commits |
| Contents | Early backend scaffold, docs, architecture, requirements |
| Verdict | Archive. Nothing unique worth carrying forward. |

---

## 3. What is actually implemented vs what the docs promise

| Capability | `reference` | `chatter` | `chatter2` |
|---|---|---|---|
| 18+ consent + terms gate | ✅ | ✅ | ✅ |
| Anonymous session + cookie | ✅ | ✅ | ✅ |
| Session resume | ✅ | ✅ | ✅ |
| Rate limiting | ✅ | ✅ | ✅ |
| Health checks | ✅ | ✅ | ✅ |
| WebSocket envelope | ✅ types only | ✅ | ✅ |
| WS auth / hello / ping | ❌ | ✅ | ✅ |
| Queue matching | ❌ | ✅ | ✅ |
| Chat messages + ack | ❌ | ✅ | ✅ |
| Typing | ❌ | ✅ | ✅ |
| Presence / disconnect grace | ❌ | ✅ | ✅ |
| Reconnect / replay | ❌ | ✅ | ✅ |
| Report / block | ❌ protocol only | ✅ | ✅ |
| Frontend chat | ❌ | ❌ | ✅ |
| Onboarding + themes | ❌ | ❌ | ✅ |
| Games | ❌ | ❌ | ❌ |
| Photos + object storage | ❌ | ❌ | ❌ |
| Profiles / interests / gender | ❌ | ❌ | ❌ |
| Connections / tags / streaks | ❌ | ❌ | ❌ |
| Echoes / Freedom Wall | ❌ | ❌ | ❌ |
| Couple rooms / stories | ❌ | ❌ | ❌ |
| Moderation dashboard | ❌ | ❌ | ❌ |
| Object storage / media worker | ❌ | ❌ | ❌ |
| Payments / Pro | ❌ | ❌ | ❌ |
| Observability (metrics/tracing) | ❌ | ❌ | ❌ |
| CI/CD | config file only | not shown | not shown |

**Conclusion:** the product features the user wants — interests, gender preference, female-first
matching, location, ratings/tags, friends, games, stories, couple rooms, themes, object storage —
are **all missing from every copy**. The existing work is a strong foundation for realtime chat
and a clean session model, not a finished product.

---

## 4. Quality findings

### 4.1 Critical

| # | Finding | Why it matters | Fix |
|---|---|---|---|
| C1 | Four divergent copies | Every hour spent on one copy may be wasted; bugs fork | Choose canonical repo; archive the others with a README pointing to it |
| C2 | `reference/` is not a git repo | No history, no rollback, no code review, no CI | `git init`, first commit, remote, branch protection |
| C3 | No end-to-end test of two real browsers | Realtime code can pass unit tests and still fail on cookie/WS/proxy | Playwright test with two contexts in CI |
| C4 | No moderation pipeline exists | A photo/wall feature without moderation is a launch blocker | Build the pipeline before enabling user media (see doc 07) |
| C5 | No age assurance beyond self-declaration | 18+ anonymous chat attracts minors; legal and safety risk | Add age-estimation vendor before paid growth; strict ban + appeal process |

### 4.2 High

| # | Finding | Fix |
|---|---|---|
| H1 | Realtime protocol differs between `reference`, `chatter`, and `chatter2` | One `docs/protocol.md`; generate/validate event types against it |
| H2 | No database migration for matches/messages/reports/photos/games | Add tables in the block that uses them; hand-written migrations |
| H3 | No object storage or presigned upload flow | Add media service + worker; see doc 07 |
| H4 | No internal moderation dashboard | Reports are stored but nobody can action them efficiently |
| H5 | No observability beyond logs | Add metrics, tracing, error tracking, dashboards, alerts |
| H6 | Frontend has no router/state architecture in `reference`; `chatter2` has one but no tests | Pick one frontend structure; add component tests + Playwright |
| H7 | Secrets/config duplicated across `.env` examples | One settings module, one `.env.example`, secret manager in prod |
| H8 | No backup/restore or disaster-recovery runbook | Define RPO/RTO; test restore |
| H9 | No load test or capacity model | k6 scenarios for match + chat + game; measure p95 latency and max concurrent sockets |
| H10 | No accessibility audit | axe + keyboard + 360px + reduced motion in CI |

### 4.3 Medium

- `chatter2` has a large single-file-ish frontend surface with many CSS files; it needs a
  component inventory and visual regression tests before it grows.
- `chatter` uses a different folder layout; porting code must translate imports and tests.
- The `reference` frontend is a single `App.tsx`; it needs routing, API client conventions, and
  state boundaries before feature work.
- No license, contributing guide, code of conduct, or security policy. Add before open-sourcing.
- No dependency update automation (Dependabot/Renovate) or lockfile audit.
- No feature flags. Every risky feature (voice, wall, photos, games) should ship behind a flag.

---

## 5. Executed consolidation plan

### Step 1 — Freeze the non-canonical copies (done conceptually)

- `chatter2/` is canonical.
- Add `ARCHIVED.md` to `chatter/`, `chatter_2/`, and `reference/` pointing at `chatter2/` (or a
  single top-level note). Do not delete anything; the blueprint and reference docs still matter.
- Keep `reference/` available read-only as the clean-layering and protocol reference.

### Step 2 — Make `chatter2/` a real repo (next infrastructure task)

`chatter2` already has a local git repo with one commit. It still needs:

```bash
cd chatter2
git add .
git commit -m "feat: conversation deck + product blueprint handoff"
git remote add origin <canonical-repo>
git push -u origin main
```

Then add branch protection, CI, and a `CODEOWNERS` file. There is no remote yet.

### Step 3 — Port patterns, not features (as files are touched)

| From | Port | Why |
|---|---|---|
| `reference/backend` | `router → service → repository` discipline, typed error contract, privacy helpers | Cleaner boundaries |
| `reference/docs` | protocol/schema structure and ADR style | One contract, written down |
| `chatter/backend` | connection-manager tests, match-coordinator edge cases | Extra coverage |
| `chatter2` itself | keep the working realtime hub, grace, retention, UI | It is the product |

Do not rewrite working code just to match the reference layout. When a file is touched for a
feature, move it toward the reference boundary and add tests around the change.

### Step 4 — One protocol, one schema, one frontend

- `chatter2/docs/PROTOCOL.md` becomes the only realtime contract.
- `chatter2/backend/alembic` is the only schema history.
- One frontend: `chatter2/frontend`.
- One CI pipeline: `ruff`, unit tests, integration tests with Postgres/Redis, `npm run build`,
  migration check. Add mypy only after the tree is typed enough to pass it.

### Step 5 — Archive old trees (after `chatter2` is green in CI)

Move `chatter/`, `chatter_2/`, and `reference/` to an `archive/` branch or a separate read-only
repo. Keep `reference/` docs accessible until its lessons are folded into `chatter2/docs`.

---

## 6. What "production grade" means here

The project should not claim production grade until all of these are true:

- [ ] One canonical repo with CI on every PR.
- [ ] Every table has a reviewed migration; `alembic upgrade head` works from empty.
- [ ] Two real browsers can match, chat, reconnect, report, and block in an E2E test.
- [ ] Object storage flow works with a fake scanner locally and a real vendor in staging.
- [ ] A moderator can review a report and action it from a dashboard.
- [ ] Rate limits, blocklists, and bans survive a Redis restart where they must.
- [ ] p95 message delivery < 200 ms locally; < 500 ms in staging across two pods.
- [ ] Load test documents max concurrent sockets and match throughput.
- [ ] Backups restore into a clean environment; RPO/RTO are written down.
- [ ] Security review: OWASP Top 10, CSP, CSRF, dependency scan, secrets scan.
- [ ] Accessibility: keyboard, screen reader, 360px, reduced motion, contrast.
- [ ] Privacy: retention job runs, delete/export works, no raw IP or exact location stored.
- [ ] Safety: report SLA, appeal path, CSAM escalation, law-enforcement process.
- [ ] On-call/runbooks and a status page exist before public launch.

---

## 7. Bottom line

The code that exists is a credible **Block 1 + partial Block 2** foundation. The product vision is
much larger. The fastest safe path is:

1. consolidate on one repo;
2. finish the realtime core (chat, matching, presence, reconnect, report/block);
3. add the identity/matching layer (interests, gender preference, safe lane, coarse location);
4. add the retention layer (connections, tags, streaks, themes, Echoes);
5. add play (games, stories, couple rooms);
6. add media + moderation + payments;
7. harden, load test, and launch in one community.

That sequence is detailed in [`10-roadmap.md`](10-roadmap.md).
