# 07 — Architecture and delivery

The existing `reference/docs/architecture.md` is a good start: API + realtime, Postgres + Redis,
RabbitMQ + worker, object storage. This document extends it for the full product: profiles,
matching, games, media, voice, payments, notifications, moderation, and scale.

---

## 1. Architecture principles

1. **Modular monolith first.** One repo, one deployable backend package, separate processes (API,
   realtime, worker, scheduler). Do not split into microservices until a measured bottleneck
   demands it.
2. **Stateless processes.** All shared state lives in Postgres, Redis, or object storage.
3. **Postgres is the source of truth.** Redis is a cache/queue/presence layer that can be lost.
4. **Async by default.** Long work (moderation, media, email, retention) goes through the queue.
5. **Fail closed for safety.** If the image scanner is down, hold the image. If age assurance is
   down, block signup. Never "fail open" on safety.
6. **One contract.** `docs/protocol.md` is the WS contract; HTTP schemas are Pydantic; migrations
   are hand-written.
7. **Observability is a feature.** Every important action has a log, metric, and trace.

---

## 2. Target shape

```
                    ┌─────────────────────────────┐
 Browser / PWA ────►│  Caddy / Cloudflare          │
                    │  TLS, WAF, CDN, WS upgrade   │
                    └──────────┬──────────────────┘
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
        ┌──────────┐    ┌──────────┐    ┌────────────┐
        │ API      │    │ Realtime │    │ Admin      │
        │ FastAPI  │    │ FastAPI  │    │ (internal) │
        │ REST     │    │ WS       │    │ moderation │
        └────┬─────┘    └────┬─────┘    └─────┬──────┘
             │               │                │
             └───────┬───────┴────────┬───────┘
                     ▼                ▼
              ┌────────────┐   ┌────────────┐
              │ PostgreSQL │   │ Redis      │
              │ durable    │   │ queue,     │
              │ truth      │   │ presence,  │
              └─────┬──────┘   │ pub/sub,   │
                    │          │ rate limits│
                    │          └─────┬──────┘
                    │                │
              ┌─────▼─────┐   ┌──────▼──────┐
              │ RabbitMQ  │   │ Object store│
              │ jobs      │   │ R2 / S3     │
              └─────┬─────┘   └──────┬──────┘
                    ▼                │
        ┌───────────────────────┐    │
        │ Workers               │────┘
        │ media, moderation,    │
        │ retention, email,     │
        │ notifications, stats  │
        └───────────────────────┘
```

### 2.1 Processes

| Process | Responsibility | Scale |
|---|---|---|
| **api** | REST: sessions, profiles, connections, wall, upload URLs, payments, reports | Horizontal, stateless |
| **realtime** | WS: chat, presence, queue, games, voice signaling | Horizontal, sticky not required |
| **worker** | Media, moderation, retention, notifications, emails, analytics | Horizontal by queue |
| **scheduler** | Streaks, daily prompts, events, cleanup, digests | Single leader (lock) |
| **admin** | Moderation/appeals/support dashboard | Internal, IP-restricted |
| **bot** | Optional: Discord/Slack ops alerts | Internal |

### 2.2 Why separate API and realtime

Already decided in ADR 0001. Keep it. A slow WS instance must not drag REST latency; they scale on
different metrics (connections vs requests).

### 2.3 What not to split yet

- Do not create a separate "matching service" until the matcher CPU or queue depth demands it.
- Do not create a separate "game service" until game load is a measurable fraction of realtime.
- Do not create a separate "user service" until profiles have independent scaling needs.

A modular monolith with clear packages is faster to build and safer to operate.

---

## 3. Package layout (target)

```
backend/app/
  core/            logging, errors, privacy, security, pagination, clock
  db/              engine, session, base
  models/          SQLAlchemy tables
  schemas/         Pydantic HTTP contracts
  repositories/    all SQL
  services/        decisions and orchestration
  routers/         thin HTTP entry points
  realtime/        envelope, connection manager, hub, channels
  games/           game definitions + engine
  stories/         story graph + engine
  media/           presigned URLs, storage adapter, image processor
  moderation/      classifiers, rules, queue, escalation
  payments/        provider adapter, ledger, webhooks
  notifications/   push, email, in-app
  workers/         job handlers
  admin/           internal dashboard routes (separate auth)
```

Rules:

- Routers never touch DB/Redis/broker directly.
- Repositories never make business decisions.
- Services commit transactions.
- Games/stories are pure functions over state; no I/O inside `apply_move`.
- Media/storage has an interface (`StoragePort`) with R2/S3/MinIO adapters.

---

## 4. Data stores

### 4.1 Postgres

- Primary + read replica when read load grows.
- PgBouncer for connection pooling at scale.
- Partition `messages` by month when >50M rows; start simple.
- Use `timestamptz`, UUIDs, CHECK constraints, partial unique indexes.
- Full-text search first (`tsvector`); add Meilisearch/OpenSearch only if wall search grows.

### 4.2 Redis

| Key | Type | TTL | Notes |
|---|---|---|---|
| `queue:{mode}:{pool}:{lang}` | ZSET | — | score = enqueue timestamp |
| `presence:{profile}` | STRING | 60s | heartbeat refresh |
| `match:{profile}` | STRING | grace | match id |
| `room:{match}` | pub/sub | — | fanout |
| `game:{id}` | HASH | 1h | active state cache |
| `rl:{scope}:{key}` | STRING | window | rate limit |
| `session:{id}` | STRING | 5m | auth cache |
| `typing:{match}:{user}` | STRING | 3s | ephemeral |
| `story:{profile}` | HASH | 1h | progress cache |

Redis persistence: AOF off for queues/presence (they can be rebuilt), but use a managed Redis with
replicas for availability. Never rely on Redis as durable storage.

### 4.3 RabbitMQ

| Exchange | Queue | Consumer |
|---|---|---|
| `media` | `media.scan` | media worker |
| `media` | `media.scan.dlq` | alerting |
| `moderation` | `moderation.review` | moderation worker |
| `notifications` | `push`, `email` | notification worker |
| `retention` | `retention.run` | scheduler/worker |
| `analytics` | `events` | analytics worker |

Rules:

- Durable queues, persistent messages, manual ack.
- Idempotency key per job; handlers are safe to retry.
- Dead-letter queue + alert.
- Prefetch limits to avoid worker overload.

### 4.4 Object storage

See the deep dive below. Private buckets, signed URLs, lifecycle rules.

### 4.5 Analytics

- Privacy-first: PostHog (self-hosted or cloud with EU region) or Plausible for page analytics.
- Product events: `session_created`, `onboarding_completed`, `queue_joined`, `match_created`,
  `first_message`, `chat_ended`, `rating_submitted`, `spark_created`, `game_started`,
  `game_finished`, `connection_created`, `wall_post_created`, `report_submitted`.
- No message bodies, no email, no exact location.
- Retention 13 months; aggregated dashboards.

---

## 5. Object storage deep dive (the part the user asked about)

### 5.1 Why not store files in Postgres or on the API server

- Postgres is for structured data; large blobs bloat backups and slow queries.
- API servers are ephemeral; a local disk disappears on deploy.
- Object storage gives cheap, durable, scalable storage + CDN + lifecycle rules.

### 5.2 Buckets

| Bucket | Public? | Purpose | Lifecycle |
|---|---|---|---|
| `chatter-quarantine` | No | Fresh uploads before scanning | Delete after 24h |
| `chatter-media` | No | Clean, re-encoded images/voice | Delete 24h after match ends |
| `chatter-public` | Yes (CDN) | Echoes images approved for public display | Delete on post deletion / 90 days |
| `chatter-backups` | No | DB backups | Per retention policy |

### 5.3 Presigned upload flow

```
1. Client: POST /v1/media/uploads
   { purpose: "chat_photo", content_type: "image/jpeg", size: 2345678 }

2. API service:
   - auth session
   - check purpose allowed (match active, threshold met, consent)
   - check rate limit (e.g., 3 uploads/day)
   - check size/type
   - create media_assets row: status=pending_upload, key=uuid
   - generate presigned PUT URL (5 min) with content-type + content-length conditions
   - return { asset_id, upload_url, headers, expires_at }

3. Client: PUT the file directly to object storage.
   No API bandwidth, no API memory.

4. Client: POST /v1/media/uploads/{asset_id}/complete
   API: HEAD object, verify size/type, set status=uploaded, enqueue media.scan.

5. Worker:
   - download to /tmp (bounded)
   - magic-byte check
   - virus scan
   - CSAM hash match
   - decode with Pillow (pixel limit)
   - strip EXIF, re-encode to WebP/AVIF, generate thumbnail
   - NSFW classifier
   - upload clean variants to chatter-media
   - delete quarantine object
   - update media_assets status=clean/rejected
   - publish media.ready / media.rejected

6. Realtime:
   - on clean: send photo.ready with a signed GET URL (5 min)
   - on rejected: send error MODERATION_FAILED, notify uploader
```

### 5.4 Presigned URL sketch (boto3 / aioboto3)

```python
async def presign_put(key: str, content_type: str, max_bytes: int) -> str:
    return await s3.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.media_bucket,
            "Key": key,
            "ContentType": content_type,
            # enforce size at the edge if the provider supports it
        },
        ExpiresIn=300,
    )
```

For Cloudflare R2, use the S3-compatible API. For local development, use MinIO with the same
interface.

### 5.5 Key naming

```
q/{yyyy}/{mm}/{uuid}.bin          # quarantine, no user data
m/{yyyy}/{mm}/{uuid}.webp         # clean image
m/{yyyy}/{mm}/{uuid}_thumb.webp   # thumbnail
v/{yyyy}/{mm}/{uuid}.opus         # voice note
```

Never include the user id, email, original filename, or match id in the key. A leaked key must not
identify a person.

### 5.6 Image processing rules

- Max 5 MB upload, max 20 MP decoded, max 4096×4096.
- Allowlist: JPEG, PNG, WebP.
- Reject SVG, GIF, HEIC, PDF, video at launch.
- Verify magic bytes (`filetype` / `python-magic`), not extension.
- Re-encode to WebP (quality 80) + AVIF later.
- Strip EXIF/GPS/ICC/comments.
- Generate 320px thumbnail and 1280px display variant.
- Add a forensic watermark (invisible or subtle) if legally allowed.
- Store `sha256` for dedupe/abuse detection; `perceptual_hash` for known-bad matching.

### 5.7 Serving

- Use signed GET URLs: 5 minutes, `response-content-disposition=inline`.
- Never expose the bucket publicly.
- CDN caches only signed URLs; purge on delete.
- `Cache-Control: private, no-store` for chat media.
- For public Echoes images, use a separate public bucket + moderation approval.

### 5.8 Failure modes

| Failure | Behaviour |
|---|---|
| Scanner down | Hold in quarantine; tell user "checking longer than usual"; never deliver |
| Virus found | Delete, mark rejected, notify uploader, log |
| CSAM hash match | Do not distribute; escalate to safety team; preserve evidence per law |
| Image bomb | Reject at decode; log |
| Oversized | Reject at presign/HEAD |
| Upload never completed | Lifecycle deletes after 24h; DB marks expired |
| Worker crash | Message unacked; retry; DLQ after N attempts |
| Storage outage | Uploads fail closed; chat text still works |
| Signed URL leaked | Short TTL + IP binding reduces risk; watermark helps forensics |

### 5.9 Cost estimate (rough, 2026)

- R2: 10 GB free, then $0.015/GB-month; egress free via Cloudflare.
- AWS S3: $0.023/GB-month + egress; use R2 for media if possible.
- Image moderation vendor: ~$1–$3 per 1,000 images; budget for peak.
- Worker compute: one small VM can handle thousands of images/day; scale horizontally.

---

## 6. Realtime evolution

### 6.1 Current

`reference` has the envelope only. `chatter2` has a working hub/channel/connection manager. Port it
into the clean package.

### 6.2 Target components

- `ConnectionManager`: session → socket, one socket per session, close old with 4005.
- `RoomHub`: match/room → local sockets; Redis pub/sub fanout across pods.
- `Sequence`: per-connection server seq; per-match message seq from Postgres.
- `Presence`: Redis key with TTL; heartbeat; grace window.
- `RateLimiter`: token bucket per session/event.
- `Backpressure`: bounded send queue; drop typing, never drop messages.
- `Reconnect`: replay last 200 messages from Redis/Postgres after `last_seq`.
- `OriginCheck`: WS `Origin` allowlist (CSWSH protection).
- `Idempotency`: `client_msg_id` unique per match.

### 6.3 Message flow

```
Client A → WS → validate → rate limit → auth match → persist message (DB)
        → assign server_seq → publish room:{match} → A + B receive chat.message
        → ack A with client seq
```

If Redis publish fails, the message is still persisted; the sender gets an error and can retry;
the recipient sees it on reconnect via replay. At-least-once delivery + client dedupe.

### 6.4 Scaling

- One pod handles ~5k–10k idle sockets with tuned event loop; measure.
- Sticky sessions are not required because room state is in Redis.
- Use a load balancer with WS idle timeout > heartbeat interval.
- Separate connection count from message throughput dashboards.

---

## 7. Games and stories state

- `game_sessions` in Postgres; active cache in Redis.
- Pure game functions; no I/O.
- Optimistic concurrency on `version`.
- Per-player views for hidden information.
- Timer worker or per-move scheduled job; server decides timeout.
- Result persisted; XP/coins ledger updated idempotently.
- Story progress persisted; co-op state in the room.

---

## 8. Voice and video

### 8.1 Voice notes (Phase 3)

- Record in browser (MediaRecorder), upload via presigned URL.
- Max 30s, opus/webm, mono.
- Transcribe for moderation only; store transcript 30 days.
- Deliver as signed URL after scan.

### 8.2 Live voice (Phase 5)

- WebRTC; use a TURN server (coturn) for NAT traversal.
- Prefer an SFU (LiveKit, mediasoup) for group rooms; P2P for 1:1.
- Consent: both users tap "start voice"; a visible indicator; easy end.
- No recording by default. If recording is ever added, both must consent and it must be obvious.
- Moderation: report button; optional short transcript snippets for review; no always-on listening.
- Cost: TURN bandwidth is the main cost; cap call length and bitrate.

### 8.3 Video (post-launch)

Do not build at launch. Video requires:

- age assurance;
- real-time nudity/CSAM detection;
- recording/evidence policy;
- bandwidth and TURN;
- a separate safety review;
- a clear consent UX.

If we build it, start with 1:1, 18+, face-blur filters, and a "camera off" default.

---

## 9. Payments and coins

### 9.1 Provider

- Razorpay (India-first) or Stripe (global). One at launch.
- Hosted checkout / payment links; never store card data.
- Webhooks with signature verification; idempotency keys.
- Reconciliation job daily.

### 9.2 Ledger

Double-entry ledger:

```
coin_ledger(id, account_id, delta, reason, ref_id, created_at)
```

- Every grant/spend is a row; balance is derived or cached.
- Idempotency key prevents double credit.
- Refunds reverse the ledger, never delete rows.
- Admin adjustments require a reason and audit log.

### 9.3 Products

- Pro subscription (monthly/annual).
- Cosmetic packs.
- Gifts.
- Event passes.
- Couple plan.

No loot boxes, no pay-to-win, no pay-to-match.

---

## 10. Notifications

- Web Push (VAPID) via a service worker.
- Email via a transactional provider (Resend/SES/Postmark) for security and digests.
- In-app notification center.
- Preferences per type + quiet hours.
- Rate limit: max 3 pushes/day except DMs.
- No message content in push payloads (privacy); just "New message from moonfox".
- Unsubscribe link in every email.

---

## 11. Search and recommendations

- Start with Postgres full-text search for Echoes and interests.
- `pg_trgm` for fuzzy name search (connections only).
- No public people search at launch (safety).
- Interest matching uses a simple weighted overlap, not ML.
- Add embeddings only if data shows the simple model is insufficient; avoid premature AI.

---

## 12. Observability and SLOs

### 12.1 Logs

- JSON structured logs with `request_id`, `session_id`, `match_id`, `route`, `latency_ms`.
- Never log tokens, raw IPs, message bodies, or image URLs with signatures.
- PII redaction middleware.

### 12.2 Metrics

| Metric | Target |
|---|---|
| API p95 latency | <200 ms |
| WS message delivery p95 | <200 ms local, <500 ms staging |
| Match rate | >70% within 60s in a seeded pool |
| Queue wait p95 | <90s |
| Error rate | <0.5% |
| Moderation P0 response | <1h |
| Report rate | <5 per 1,000 matches (trend down) |
| Uptime | 99.9% |

### 12.3 Tracing

- OpenTelemetry across API, realtime, worker.
- Trace a message from send to delivery.
- Sentry for exceptions with release tags.

### 12.4 Dashboards

- Growth: signups, onboarding completion, first chat, D1/D7/D30.
- Matching: queue depth, wait time, match rate, gender balance.
- Chat: messages/min, delivery latency, reconnect rate, drop rate.
- Safety: reports, actions, SLA, appeals, blocks.
- Media: uploads, scan latency, rejection rate, queue depth.
- Payments: conversion, churn, refunds, failed webhooks.
- Infra: CPU, memory, DB connections, Redis latency, queue depth.

### 12.5 Alerts

- P0: safety queue backlog, CSAM vendor down, DB down, Redis down, auth failures spike.
- P1: message latency >1s, queue depth >1000, worker DLQ >0, payment webhook failures.
- P2: disk >80%, backup failed, certificate expiry.

---

## 13. Security engineering

- OWASP ASVS Level 2 baseline.
- CSP with nonce; no inline scripts.
- CSRF tokens for cookie-auth POST/PUT/DELETE.
- WS origin allowlist + cookie auth.
- Rate limits at edge and app.
- Input validation at every boundary.
- Output encoding; React escapes by default; never `dangerouslySetInnerHTML` for user content.
- SSRF protection for link previews (if added): allowlist, no private IPs.
- File upload: magic bytes, size, decode, re-encode, no SVG.
- Secrets: environment/secret manager; rotate; scan git history.
- Dependency: Dependabot/Renovate, `pip-audit`, `npm audit`, lockfiles.
- SAST/DAST in CI; annual pen test; bug bounty.
- Admin: SSO, 2FA, IP allowlist, audit log.

---

## 14. Testing and CI

### 14.1 Test pyramid

| Layer | Tools | What |
|---|---|---|
| Unit | pytest | services, game rules, scoring, privacy |
| Integration | pytest + httpx | routers + DB + Redis (testcontainers) |
| Contract | pytest | envelope vs docs/protocol.md |
| E2E | Playwright | two browsers: gate → match → chat → game → report |
| Load | k6 | 1k/5k/10k sockets, message throughput |
| Security | OWASP ZAP, pip-audit, npm audit | baseline |
| Accessibility | axe-core, Lighthouse | WCAG AA |
| Visual | Playwright screenshots | tokens/themes |

### 14.2 CI pipeline

```
1. lint: ruff, eslint, prettier
2. type: mypy, tsc
3. unit + integration: pytest, vitest
4. build: docker images, frontend
5. migrations: alembic upgrade head on empty DB
6. e2e: Playwright (compose stack)
7. security: pip-audit, npm audit, secrets scan
8. deploy to staging on main
9. smoke: health, two-browser chat
```

### 14.3 Definition of done

- Tests for every new behaviour.
- Migration reviewed.
- Protocol doc updated first.
- Feature flag + kill switch.
- Metrics/dashboards.
- Runbook if operational.
- Accessibility check.
- Security review for user input/media.

---

## 15. Scaling and capacity

### 15.1 Early (0–10k MAU)

- One API VM, one realtime VM, one worker, managed Postgres, managed Redis, R2.
- Caddy on the edge.
- Single region.

### 15.2 Growth (10k–100k MAU)

- 2+ API, 2+ realtime, 2+ workers.
- Postgres read replica + PgBouncer.
- Redis with replica + sentinel/managed failover.
- CDN for static + media.
- Separate moderation vendor quota.
- Queue-based autoscaling.

### 15.3 Scale (100k+)

- Partition messages; archive old matches.
- Shard by region if latency demands.
- Dedicated media service.
- SFU cluster for voice.
- Data warehouse for analytics.
- On-call rotation + SRE.

### 15.4 Capacity math (rough)

- 10k concurrent sockets per realtime pod (tune; measure).
- 1k messages/sec per pod with batching? Measure; start with 200/sec target.
- Postgres can handle 5k writes/sec with tuning; messages are the hot path.
- Redis pub/sub fanout is cheap; room channels are small.
- Object storage is not on the hot chat path.

---

## 16. Deployment and disaster recovery

- Docker images, immutable tags, SBOM.
- Blue/green or canary; feature flags for risky changes.
- Migrations: backward-compatible, expand/contract, no destructive change in one deploy.
- Backups: Postgres PITR + daily snapshot; object storage versioning/lifecycle.
- RPO 15 min, RTO 1 hour for launch; improve with scale.
- Restore drill quarterly.
- Status page + incident comms templates.
- Runbooks for Redis loss, DB failover, queue backlog, moderation surge, payment outage.

---

## 17. Acceptance tests

- [ ] `alembic upgrade head` works from an empty database.
- [ ] A presigned upload cannot exceed the size/type limits.
- [ ] An image is never served before `status=clean`.
- [ ] EXIF/GPS is absent from the processed image.
- [ ] A signed URL expires and cannot be reused.
- [ ] Redis down pauses matching but does not corrupt active matches.
- [ ] Postgres down returns readiness 503 and does not lose queued jobs.
- [ ] RabbitMQ down holds media uploads instead of delivering unmoderated content.
- [ ] Two realtime pods can deliver a message between partners.
- [ ] Reconnect replays only messages after `last_seq`.
- [ ] A duplicate `client_msg_id` stores one message.
- [ ] A game move with a stale version is rejected.
- [ ] A payment webhook is idempotent.
- [ ] A push notification contains no message body.
- [ ] p95 message delivery <500 ms in staging.
- [ ] Load test documents max sockets and match throughput.
- [ ] Backup restore succeeds in a clean environment.
