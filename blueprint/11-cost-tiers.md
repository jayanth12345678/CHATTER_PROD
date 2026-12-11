# 11 — Cost tiers: launch cheap, go premium after revenue

The product must survive on a **small budget at launch** and still be designed so the expensive,
best-in-class experiences (live voice, video, AI, media) can be switched on later without a rewrite.

This document is the cost contract. If a feature cannot run on Tier 0 or Tier 1, it does not ship
in Phase A. It is designed now, built behind an interface, and deployed when the business can pay
for it.

> Prices are 2026 planning estimates, not quotes. Re-check before committing. Currency: USD/month
> unless noted. The point is the order of magnitude and the architecture, not the exact invoice.

---

## 1. The four tiers

| Tier | Name | Who | Monthly cost | Capacity target | What runs |
|---|---|---|---|---|---|
| **T0** | Campus beta | 0–500 users, 1 campus | **$0–25** | ~100–300 concurrent sockets | Text chat, matching, onboarding, icebreakers, themes |
| **T1** | Public launch | 500–10k MAU | **$40–120** | ~1–3k concurrent sockets | T0 + connections, streaks, simple games, text wall, push |
| **T2** | Growth | 10k–100k MAU | **$250–800** | 10k+ concurrent sockets | T1 + photos, voice notes, moderation vendor, Pro, analytics |
| **T3** | Premium / full experience | 100k+ MAU, revenue-positive | **$1.5k–5k+** | Multi-city, multi-region | T2 + live voice, video, AI, 24/7 moderation, age assurance |

**Launch rule:** start at T0, move to T1 only when the beta proves retention. Do not rent for T3
before T3 revenue exists.

---

## 2. T0 — Campus beta ($0–25)

### Recommended shape

| Piece | Choice | Cost | Why |
|---|---|---|---|
| Compute | One small VPS (Hetzner CX22/CX32 or Fly.io shared) | $5–15 | API + WS + worker in one process group |
| Postgres | Neon free / Supabase free / self-hosted on the VPS | $0 | Managed free tier is safer than self-hosted for backups |
| Redis | Upstash free or Redis on the same VPS | $0–5 | Presence, queues, rate limits |
| Edge | Cloudflare free (DNS, CDN, WAF, Turnstile) | $0 | TLS, bot protection, caching |
| Object storage | None at launch (no photos) | $0 | Add R2 only when photos ship |
| Queue | None (FastAPI background task or Postgres job table) | $0 | RabbitMQ is not justified yet |
| Errors | Sentry free | $0 | 5k events/month is enough |
| Uptime | Better Stack / UptimeRobot free | $0 | One HTTP + one WS check |
| Email | Resend free / SMTP | $0 | Security and legal only |
| Domain | `.com` / `.app` | $1–2 | Annualised |

**Total:** roughly **$6–22/month**. This is the target for the first public link.

### What T0 can handle

- A few hundred concurrent chat sockets on one 4 GB VPS, if the event loop is not blocked.
- Text messages, typing, matching, presence, reconnect.
- Simple games with event-driven state (no per-room tick loops).
- A text-only wall with human review (labor, not infra).
- No images, voice, video, AI, or heavy analytics.

### T0 guardrails

- Hard caps: 5 MB uploads are irrelevant (no uploads); message length 2,000; history replay 200.
- Retention: messages 30 days, presence TTL 60s, queue max age 20 min.
- One worker process; no per-user cron.
- Feature flags off for photos/voice/games beyond the launch set.
- Budget alert at $25; provider spending cap where available.

---

## 3. T1 — Public launch ($40–120)

Add resilience and the first retention features, not heavy media.

| Piece | Choice | Cost |
|---|---|---|
| Compute | 2× small VPS or 1× 8 GB VPS | $15–40 |
| Postgres | Managed 1–2 GB with daily backups (Neon Launch / Supabase Pro) | $19–25 |
| Redis | Managed 256 MB–1 GB (Upstash / Redis Cloud) | $10–30 |
| Object storage | Cloudflare R2 (only when wall images ship) | $1–10 |
| Email | Resend / Postmark | $0–15 |
| Errors + logs | Sentry Team + Better Stack | $26–40 |
| Push | Web Push (VAPID) | $0 |
| CDN/WAF | Cloudflare free/Pro | $0–20 |

**Total:** **$70–180**; optimise to **$40–120** by keeping one VPS and managed DB/Redis.

### What T1 unlocks

- Connections, streaks, positive stamps, Spark.
- 4–6 simple games; text wall with reactions.
- PWA install + web push.
- Basic moderation dashboard (internal, password + IP allowlist).
- Horizontal realtime pods (2) behind the load balancer.

### T1 guardrails

- Images still off unless the media worker + moderation vendor are funded (that is T2).
- No live voice/video.
- One region, one database.
- Weekly restore test; daily backups.

---

## 4. T2 — Growth ($250–800)

This is where media and money arrive.

| Piece | Choice | Cost |
|---|---|---|
| Compute | 2–4 app nodes + 1 worker | $60–160 |
| Postgres | Managed HA, 4–8 GB, read replica | $70–200 |
| Redis | Managed 1–4 GB with replica | $30–80 |
| Queue | CloudAMQP / managed RabbitMQ | $20–60 |
| Object storage | R2 100 GB–1 TB + operations | $5–30 |
| Image moderation | Hive / Sightengine / AWS Rekognition | $50–300 |
| Age assurance | Yoti / Persona (per check) | $50–300 |
| Email/push | Transactional + push service | $20–50 |
| Observability | Sentry + metrics + logs | $50–150 |
| Payments | Provider fees only (2–3%) | variable |

**Total:** **$350–1,300**, target **$250–800** with usage discipline.

### What T2 unlocks

- Photo unlock in chat, wall images, voice notes (async).
- Moderation vendor + CSAM hash matching + human review rota.
- Pro subscription, cosmetics, gifts, event passes.
- Analytics warehouse / product experiments.
- Multi-city pools and local walls.

### T2 guardrails

- Every image passes the quarantine → scan → re-encode → clean pipeline.
- 24h retention for chat media; signed URLs only.
- Per-user upload limits and cost alarms.
- No video yet.

---

## 5. T3 — Premium / full experience ($1.5k–5k+)

This is the “best version” the user wants — switched on only when the business can carry it.

| Piece | Why it is expensive | Cost range |
|---|---|---|
| **Live voice (1:1)** | TURN relay bandwidth; STUN is cheap, TURN is not | $100–500 |
| **Group voice / SFU** | LiveKit/mediasoup cluster, bandwidth, recording | $300–1,500 |
| **Video chat** | 10–50× voice bandwidth + real-time moderation | $500–3,000 |
| **AI features** | Per-token cost at scale (icebreakers, translation, summaries) | $100–1,000 |
| **24/7 human moderation** | The largest recurring cost; 3–5 FTE or vendor | $1,000–4,000 |
| **Age assurance at scale** | Per-verification vendor fee | $0.10–1.00/user |
| **Multi-region** | Data residency, replication, on-call | $500–2,000 |
| **Mobile apps** | Build/release CI, store fees, device testing | $200–600 |

### What T3 unlocks

- Live voice and video with consent, reporting, and no recording by default.
- AI social lubricants (never AI companions as the core product).
- Translation and global pools.
- 24/7 trust & safety with published SLAs.
- Campus/city expansion and creator/ambassador programs.

### T3 rule

Do not enable a T3 feature without:

1. a moderation plan that covers it;
2. a cost cap and per-user limit;
3. a feature flag and kill switch;
4. a measured unit cost (e.g., cost per 1,000 call-minutes);
5. revenue or funding that covers it for at least 6 months.

---

## 6. Feature cost matrix

| Feature | Infra cost | Main driver | Tier | Decision |
|---|---|---|---|---|
| Text chat / matching / presence | Very low | CPU + Redis ops | T0 | Build now |
| Conversation Deck (icebreakers) | ~$0 | Static content | T0 | **Done** |
| Themes / profile cards | ~$0 | DB rows | T0 | Build now |
| Positive stamps / Spark | Very low | DB rows | T1 | Build now |
| Connections / streaks | Very low | DB rows + push | T1 | Build now |
| Simple games | Low | CPU + state | T1 | Build now |
| Text wall + reactions | Low | DB + human review (labor) | T1 | Build now |
| PWA + web push | Low | Push service | T1 | Build now |
| Photos in chat | Medium | Storage + moderation per image + worker | T2 | After moderation vendor |
| Wall images | Medium | Storage + moderation + CDN | T2 | After chat photos |
| Voice notes | Medium | Storage + transcription/moderation | T2 | After photos |
| Live voice (1:1) | High | TURN bandwidth | T3 | After revenue |
| Group voice / video | Very high | SFU + bandwidth + moderation | T3 | After strong revenue |
| AI icebreakers / translation | Medium–high | Per-token API | T3 | Curated deck first |
| Stories (text) | Low | Content + authoring | T1–T2 | After core loops |
| Couple rooms | Low | DB + UI | T2 | After connections |
| Age assurance | Medium | Per-check vendor | T2–T3 | Before paid growth |
| 24/7 moderation | Very high | People | T3 | Before scale spend |

---

## 7. Cheap-by-design architecture

These choices keep the launch bill small without painting us into a corner:

1. **One deployable backend package, separate processes.** API, realtime, worker, scheduler can
   run on one VPS at T0 and split later. No microservices, no Kubernetes.
2. **Postgres is the source of truth; Redis is disposable.** No expensive queue until media.
3. **No RabbitMQ at launch.** Use the database/outbox or FastAPI background tasks for the few
   asynchronous jobs. Add a broker when media/moderation needs it.
4. **No object storage until photos.** Text and games need none.
5. **No AI at launch.** Curated content is cheaper, safer, and faster.
6. **No video at launch.** Text + voice notes are the intimate formats; video is a T3 bet.
7. **Event-driven games.** No per-room tick loop; timers fire only on turns.
8. **Short retention.** Messages 30 days; media 24h; presence TTL; smaller backups.
9. **Aggressive image limits when media ships.** 5 MB, 20 MP, WebP re-encode, 320px thumbnail.
10. **Cloudflare + R2.** Free/cheap egress, WAF, Turnstile, CDN.
11. **One region.** Latency is fine for a campus/city launch; multi-region is a T3 problem.
12. **Feature flags + kill switches.** Turn off an expensive feature before the bill explodes.

### Interfaces that protect the premium future

Even at T0, define ports so the heavy versions plug in without rewrites:

```python
class StoragePort(Protocol): ...
class ModerationPort(Protocol): ...
class VoicePort(Protocol): ...
class PaymentPort(Protocol): ...
class PushPort(Protocol): ...
```

Local/dev adapters can be no-ops or MinIO/fake implementations. Production adapters are added at
the tier where they become affordable. The domain code never imports a vendor SDK directly.

---

## 8. Scaling triggers

Move up a tier only when one of these is true for two consecutive weeks:

| Trigger | Threshold | Action |
|---|---|---|
| CPU | p95 > 65% on the API/WS node | Add a node or resize |
| Memory | > 75% sustained | Resize or fix a leak |
| WS connections | > 2,000 per pod (measured, not guessed) | Add a pod |
| p95 message delivery | > 500 ms | Profile, then scale |
| Queue wait p95 | > 90 s in a seeded pool | Add supply/events, not just servers |
| DB connections | > 80% of pool | PgBouncer or a bigger plan |
| Redis latency | p95 > 10 ms | Managed upgrade or fewer round trips |
| Storage | > 70% of plan | Archive/expire or upgrade |
| Moderation backlog | > 24h | Add a moderator before adding users |
| Revenue | Covers next tier for 6 months | Move up |

**Never scale on vanity.** A bigger bill with the same retention is just a faster way to run out
of money.

---

## 9. Cost per 1,000 MAU (rough planning model)

Assumptions: 10% DAU/MAU, 10 messages per DAU/day, 2 matches per DAU/week, text only at T0/T1.

| Tier | Fixed infra | Variable (media/AI/voice) | Est. cost / 1k MAU |
|---|---|---|---|
| T0 | $20 | $0 | **$2–4** |
| T1 | $100 | $10–30 | **$2–5** |
| T2 (photos + voice notes) | $500 | $100–300 | **$6–12** |
| T3 (live voice/video/AI) | $2,500 | $1,000+ | **$20–50+** |

These are orders of magnitude, not forecasts. Measure the real numbers before pricing Pro.

---

## 10. What we deliberately defer

| Feature | Why defer | What to build now instead |
|---|---|---|
| Live voice/video | TURN/SFU bandwidth + real-time moderation | Voice notes later; text + games now |
| Video profiles | Moderation cost + looks pressure | Illustrated avatars, vibe cards |
| AI companions | Per-token cost + ethical risk | Curated icebreakers, human chat |
| AI translation | Per-message cost | Language pools first |
| Photo galleries | Storage + moderation + revenge-porn risk | One consent-gated photo at T2 |
| Global launch | Empty queues + moderation burden | One city/campus, then expand |
| 24/7 moderation | People cost | Vendor + on-call rota, extend with growth |
| Kubernetes/microservices | Operational cost at small scale | Modular monolith + processes |
| Data warehouse | Cost + complexity | Postgres + privacy-first analytics |

---

## 11. The one-page budget

### Launch (T0/T1)

```
VPS (API + WS + worker)             $10
Managed Postgres                    $19
Managed Redis                       $10
Domain                              $2
Cloudflare                          $0
Sentry / uptime                     $0–26
Email                               $0–10
----------------------------------------
Total                               ~$41–77 / month
```

This is the number to defend. If a proposed feature adds more than **$20/month** before launch,
it waits.

### Premium (T3, after revenue)

```
Compute (multi-node)                $300
Managed Postgres HA                 $250
Managed Redis                       $80
Queue                               $50
Storage + CDN                       $100
Voice/video (TURN/SFU)              $800
AI + translation                    $300
Moderation vendor                   $500
24/7 human moderation               $2,000
Observability + tools               $200
----------------------------------------
Total                               ~$4,580 / month
```

This is the version where Chatter can offer the best voice, video, safety, and scale. It is
earned, not assumed.

---

## 12. Acceptance tests for the cost contract

- [ ] The launch stack runs with one VPS, one managed Postgres, one managed Redis, and no broker.
- [ ] A feature flag can disable photos/voice/video without a deploy.
- [ ] The monthly bill has an alert at 50%, 80%, and 100% of budget.
- [ ] No heavy vendor SDK is imported by domain code; only adapters.
- [ ] Chat text still works when object storage or the media worker is down.
- [ ] Image scanning fails closed (no unmoderated delivery).
- [ ] Voice/video cannot be enabled without a per-minute cost estimate and a cap.
- [ ] Every tier has a documented rollback to the previous tier.
- [ ] Cost per 1,000 MAU is measured, not guessed, before changing tiers.
- [ ] A feature that cannot run on T0/T1 is explicitly listed as deferred, not half-built.
