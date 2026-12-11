# 10 — Roadmap, execution, and launch

**Execution update (2026-12-11).** The canonical repo is now `chatter2/`, not `reference/`.

`chatter2` already implements most of the original launch slice: consent/session, realtime chat,
matchmaking, presence, reconnect, reports/blocks, onboarding, themes, and tests. The first new
increment — the Conversation Deck (icebreakers) — is shipped and verified with the full backend
suite (13 tests) and a frontend production build.

So the near-term plan changed. We no longer re-build Block 2–4 in `reference`. We verify and harden
what `chatter2` already has, add CI, then move straight into the identity/matching layer (Phase B).
The sections below remain as the **acceptance checklist** and as the clean-layering reference for
anything ported later. Do not re-implement working features just to match the old block plan.

**Reality check.** There are two roadmaps in this workspace:

1. **The block roadmap** in `reference/docs/blocks.md` — the original 26-day vertical slice. It is
   a teaching/acceptance track for the reference tree, not the product path anymore.
2. **The product roadmap** in this document — the full vision. It runs for 12+ months.

The launch slice is still Phase A of the product roadmap. It is simply already 70% built in
`chatter2`. The product roadmap must not be used as an excuse to skip verification, CI, or safety.

---

## 1. Phase map

| Phase | Name | Duration | Goal | Exit criterion |
|---|---|---|---|---|
| **A** | Launch slice | Verify + finish, ~3 weeks | Two strangers can safely chat, play one game, and report | Public beta in one campus/city |
| **B** | Identity + matching | 4–6 weeks | Interests, vibe card, gender preference, safe lane, connections, tags, streak | 40% of active users return in week 2 |
| **C** | Play + community | 6–8 weeks | 8 games, Echoes wall, themes, PWA, push | 25% of DAU play a game or post weekly |
| **D** | Media + money | 6–8 weeks | Photos, voice notes, Pro, cosmetics, moderation dashboard | First 1,000 paying users; media rejection <5% |
| **E** | Depth | 8–12 weeks | Couple rooms, stories, voice calls, circles, tournaments | Couples are the top retention segment |
| **F** | Scale | ongoing | Multi-city, multi-language, mobile apps, creator program | Unit economics positive per cohort |

---

## 2. Phase A — launch slice (the next four weeks)

This is the original block plan, retained as the acceptance checklist. In the canonical
`chatter2`, chat, matching, presence, reconnect and reports already pass this shape and the full
suite is green. The remaining launch gaps are one server-authoritative game, safety hardening,
polish, and deploy. Photos are intentionally deferred to Tier 2.
**Do not re-implement a working feature to match a block.** New product ideas go into Phase B.

### Week 1 — Block 2: live chat

**Deliverable:** two authenticated browsers exchange messages over WS.

Tasks:

1. Add WS events to `docs/protocol.md`: `chat.send`, `chat.message`, `chat.ack`, `typing.start`,
   `typing.stop`, `error`.
2. Add `matches` and `messages` tables (migration 0002) with:
   - `matches`: id, participant_a, participant_b, status, created_at, ended_at;
   - `messages`: id, match_id, sender_id, body, client_msg_id, server_seq, created_at;
   - unique `(match_id, client_msg_id)`, index `(match_id, server_seq)`.
3. Implement `realtime/connection_manager.py`: session→socket registry, one socket per session,
   close-old-with-4005.
4. Implement `realtime/hub.py`: match room fanout, Redis pub/sub for cross-pod later (local first).
5. Implement `services/chat_service.py`: validate, rate-limit, persist, assign seq, publish.
6. Implement `routers/ws.py`: origin check, cookie auth, hello, ping/pong, envelope validation.
7. Frontend: chat screen with header, message list, composer, typing, connection states.
8. Tests: two clients, typing isolation, malformed event, duplicate send, rate limit.

**Acceptance:** the three Block 2 checks in `docs/blocks.md`, plus:
- [ ] A duplicate `client_msg_id` stores one row and acks both attempts.
- [ ] A message from a non-participant is rejected with `FORBIDDEN`.
- [ ] The socket survives a malformed payload and returns `error`.

### Week 2 — Block 3 + 4: matching, presence, reconnect

**Block 3 tasks:**

1. Add `queue` service + Redis ZSET per pool; longest-wait first.
2. Add `presence` service (Redis TTL 60s, heartbeat).
3. Match coordinator: pop two compatible users, lock, create match, notify both.
4. Frontend: queue screen with honest wait, cancel, match intro.
5. Tests: three waiters → oldest first; two realtime instances → cross-instance match; presence
   flips offline within 5s.

**Block 4 tasks:**

1. 30s disconnect grace; `partner_lost` end event.
2. Sequence-based replay: `chat.replay` with `last_seq`.
3. Skip: ends match, requeues both, no cross-room leak.
4. Rate limits per session (messages, queue joins, skips).
5. Tests: reconnect within grace replays only newer messages; skip behavior; duplicate delivery.

**Acceptance:** Block 3 and Block 4 checks, plus:
- [ ] A user cannot be in two matches at once (DB unique partial index + Redis lock).
- [ ] Skip twice in 60s triggers a short cooldown.
- [ ] Redis restart pauses matching, does not corrupt active matches.

### Week 3 — one game + safety hardening (photos deferred)

**Canonical note:** photos are a **Tier 2** feature because they need object storage, a media
worker, and a moderation vendor. Do not put them in the cheap launch. The launch slice uses text
and report/block only; photo tasks move to Phase D.

**Game tasks (one game only — Connect 4):**

1. Add game events to protocol: `game.invite`, `game.accept`, `game.decline`, `game.move`,
   `game.state`, `game.result`, `game.leave`.
2. `games/connect4.py`: pure rules, win detection, valid moves.
3. `services/game_service.py`: version check, atomic update, timeout, result.
4. Frontend: board, turn timer, invite card, result card.
5. Tests: no client win claim; stale move rejected; concurrent moves atomic.

**Safety tasks (launch):**

1. Verify `reports`, `blocks`, evidence snapshot, and block-aware matching end to end.
2. Add a moderation queue view (internal) and an action/audit stub.
3. Confirm report categories, priority, and 18+ escalation copy.
4. Rate-limit reports; ensure a report cannot be used to spam.
5. Tests: blocked pair never matched; report snapshot visible; block severs an active match.

**Acceptance:**
- [ ] Game invite can be declined without ending the chat.
- [ ] No client can claim a win; a stale move is rejected.
- [ ] Report snapshots the last 20 messages and is visible to an admin stub.
- [ ] A blocked pair is never matched again, in either direction.

**Deferred to Phase D / Tier 2:** `media_assets`, presigned uploads, RabbitMQ scan worker,
EXIF stripping, NSFW vendor, photo consent gate, blur. See
[`06-safety-privacy.md`](06-safety-privacy.md) and [`07-architecture-delivery.md`](07-architecture-delivery.md).

### Week 4 — Block 7 + 8: polish, deploy, verify

**Block 7 tasks:**

- Design tokens in `tokens.css` (already started); apply to all components.
- Mobile-first at 360px; keyboard-aware composer; safe-area insets.
- Loading, empty, error, offline states for every async action.
- Accessibility: focus rings, aria-live, reduced motion, 44px targets.
- Micro-interactions: match pulse, message settle, typing dots, gentle toast.

**Block 8 tasks:**

- Caddy + HTTPS; readiness gate; structured logs; Sentry.
- Metrics dashboard: error rate, WS connections, queue depth, p95 latency.
- k6 load test; document breaking point.
- Backup/restore drill; runbook; status page stub.
- Playwright two-browser E2E in CI.

**Acceptance:** Block 7 and 8 checks, plus:
- [ ] `alembic upgrade head` from empty DB.
- [ ] Two browsers complete gate → match → chat → game → report in CI.
- [ ] p95 message delivery <200 ms local, <500 ms staging.
- [ ] Rollback to previous image works.

### Phase A launch checklist (non-negotiable)

- [ ] 18+ gate, terms, privacy, safety links.
- [ ] Report/block from chat, with evidence.
- [ ] Human moderation rota for the beta window (even if part-time).
- [ ] Rate limits and Turnstile at the door.
- [ ] No raw IP, no exact location, no message bodies in logs.
- [ ] Incident contact + takedown email published.
- [ ] One campus/city seeded with 50+ invited users before public link.
- [ ] Kill switch for chat, matching, uploads, and games.

---

## 3. Phase B — identity and matching (weeks 5–10)

**Goal:** the product becomes *Chatter*, not a generic Omegle.

| Sprint | Work | Acceptance |
|---|---|---|
| B1 | Profiles, vibe card, display-name filter, avatar | A user can create and edit a vibe card; refused names explain why |
| B2 | Interests taxonomy + picker + match score | Match shows a true "why you matched" line; score components logged |
| B3 | Gender, looking-for, fallback, boundaries | Impossible preferences never silently violate consent; fallback only if opted in |
| B4 | Safe Lane + first-timer boost + fairness dashboard | Safe Lane users match faster; reported users excluded pending review |
| B5 | Connections, requests, limits, offline messages | Mutual consent only; free 3 / Pro 20; removal frees a slot instantly |
| B6 | Positive stamps + Spark | Rating only after 3 min + 5 messages; one-sided yes notifies nobody; mutual creates Spark |
| B7 | Streaks + savers + Streak Garden | Missed day wilts, never deletes; quiet hours respected |
| B8 | Coarse location + ghost mode | Never more precise than `same_city`; both sides opt in |

**Metrics gate to Phase C:**

- D7 retention ≥ 25% for invited cohort.
- Match rate ≥ 70% within 60s in the seeded pool.
- Reports per 1,000 matches ≤ 8 and trending down.
- Women's 7-day retention ≥ 80% of men's (a gap signals a safety problem).

---

## 4. Phase C — play and community (weeks 11–18)

| Sprint | Work | Acceptance |
|---|---|---|
| C1 | Theme Studio + chat backgrounds + stickers | 6 themes pass WCAG AA; no hardcoded hex |
| C2 | Game engine generalization + 4 conversation games | Invite/decline; both answers revealed; rematch |
| C3 | Connect 4, Draw & Guess, Memory Duel, Tic-Tac-Toe | Server-authoritative; stale move rejected; spectator-safe |
| C4 | Echoes wall: posts, categories, reactions, replies | Human review before publish; report; author delete |
| C5 | Polls, song dedications, daily prompt, content warnings | Results after vote; no PII; resources card |
| C6 | PWA + push + notification preferences | Installable; quiet hours; no message body in push |
| C7 | Chat Wrapped v1 | Share card contains no names, messages, or locations |
| C8 | Moderation dashboard v1 + audit log + appeals | Every action logged; appeal by a different reviewer |

**Metrics gate to Phase D:**

- ≥ 25% of DAU play a game or post on Echoes weekly.
- Wall report rate < 2%.
- D30 retention ≥ 12%.

---

## 5. Phase D — media and money (weeks 19–26)

| Sprint | Work | Acceptance |
|---|---|---|
| D1 | Photo unlock in chat + media pipeline hardening | Consent + threshold + blur; never before clean; EXIF stripped |
| D2 | Voice notes (Pro) + transcription for moderation | 30s max; signed URL; transcript not shown by default |
| D3 | Pro subscription + entitlements | Webhook idempotent; no card data stored; cancel works |
| D4 | Cosmetics: frames, themes, sticker packs, gifts | Direct purchase only; no loot boxes |
| D5 | Ads on wall/waiting only | Never inside chat; opt-out honored |
| D6 | Moderation vendor + CSAM escalation + age estimation | P0 review <1h; false-positive appeal path |
| D7 | Privacy center: export, delete, consent withdrawal | Export completes <24h; delete severs connections |
| D8 | Load test 10k sockets + capacity plan | Documented breaking point and cost per 1k MAU |

**Metrics gate to Phase E:**

- ≥ 3% free-to-Pro conversion or ≥ 1,000 paying users.
- Media rejection rate < 5%; moderation P0 SLA met 95%.
- Gross margin per cohort positive after moderation + storage + TURN.

---

## 6. Phase E — depth (weeks 27–38)

- Duo Rooms + Couple Quest + memory jar.
- Couple-vs-couple game nights (consent from all four).
- Interactive stories (solo + co-op) with content warnings.
- Live voice calls (WebRTC + TURN, consent, no recording).
- Campus/city circles + Campus Cup tournament.
- Slow Burn, Time Capsule, Closure Letter.
- Missed Connections with claim-by-secret-detail.
- Second Chance, Mystery Match, Orbit view.
- Creator rooms and a creator/ambassador revenue share.

**Gate:** couples and connections are the top two retention segments; voice report rate is within
1.5× text report rate.

---

## 7. Phase F — scale (month 9+)

- Second city, second language; only after local density is proven.
- React Native apps (share the API; rebuild UI natively).
- Data warehouse + experimentation platform.
- Dedicated media service, SFU cluster for group voice.
- On-call rotation, SRE, incident reviews.
- Transparency report, external safety audit, bug bounty.
- Regional compliance (DSA/OSA, DPDP, GDPR) and local moderation.

---

## 8. Team shape

| Phase | Engineering | Design | Trust & Safety | Growth/Ops |
|---|---|---|---|---|
| A | 1–2 full-stack | 0.5 | 0.5 + vendor | founder |
| B | 2 backend, 1 frontend | 1 | 1 | founder |
| C | 2 backend, 2 frontend | 1 | 1.5 | 1 |
| D | 3 backend, 2 frontend, 1 infra | 1.5 | 2 | 1 |
| E | 4 backend, 3 frontend, 1 infra | 2 | 3 | 2 |
| F | 6+ | 3+ | 5+ | 3+ |

**Non-negotiable:** Trust & Safety is staffed *before* growth spend, not after. The most common
failure mode of this category is scaling users faster than moderators.

---

## 9. Metrics that matter

### North star

**Weekly Meaningful Conversations (WMC):** matches where both send ≥5 messages, the chat lasts
≥3 minutes, and neither reports/blocks.

### Funnel

| Stage | Metric | Target (Phase B) |
|---|---|---|
| Acquisition | Landing → gate complete | >60% |
| Onboarding | Gate → first queue | >80% |
| Matching | Queue → match <60s | >70% |
| Conversation | Match → 5 messages both | >40% |
| Connection | Chat → Spark/connection | >15% |
| Retention | D1 / D7 / D30 | 40% / 25% / 12% |
| Safety | Reports per 1,000 matches | <8 |
| Health | p95 delivery | <500 ms |

### Counter-metrics (must not regress)

- Reports per 1,000 matches.
- Block rate.
- Women's retention vs men's.
- Moderation backlog and SLA breaches.
- Queue wait p95.

Every experiment is judged on the north star **and** the counter-metrics. A growth win with a
safety regression is a loss.

---

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Cold start (empty queues) | High | High | One campus/city; ambassadors; honest waits; game queue; wall |
| Gender imbalance | High | High | Safe Lane; women-led events; quality brand; no fake profiles |
| Minors | Medium | Severe | Age estimation before ads; device bans; reporting; zero tolerance |
| Harassment | High | Severe | Text-first; consent; filters; fast moderation; eject |
| Moderation cost | High | High | Vendor classifiers + small human team + community flaggers |
| Scope creep | High | High | Block discipline; feature flags; this roadmap |
| Four codebases | Certain | High | Consolidate on `reference/` before Phase B |
| Monetization too early | Medium | High | No pay-to-connect; Pro after retention is proven |
| Burnout (founder) | Medium | High | One block per session; visible progress; delegate moderation |
| Legal/regulatory | Medium | High | Counsel before launch; age assurance; privacy by design |

---

## 11. Launch plan (Phase A exit)

### T‑14 days

- Freeze features. Only bug fixes.
- Seed 2–3 campuses with 50 ambassadors each.
- Dry-run moderation rota, incident drill, backup restore.
- Legal review of terms/privacy/safety.
- Load test at 3× expected peak.

### T‑7 days

- Closed beta, 100 users, invite-only.
- Watch: match rate, first-message rate, reports, crashes.
- Fix only launch blockers.

### T‑0

- Public beta in one city.
- Landing page with a clear promise and safety page.
- Campus events: game nights, Echoes prompts, women-only safe-lane beta.
- Status page live; support email monitored.

### T+14 days

- Review WMC, D7, reports, queue depth.
- Decide: expand to a second campus, or fix density first.
- Publish a short transparency note: reports received, actions taken, what changed.

---

## 12. Definition of done (every feature, every phase)

- [ ] Protocol/schema updated before code.
- [ ] Migration reviewed; works from empty DB.
- [ ] Router → service → repository layering respected.
- [ ] Typed; `ruff`, `mypy`, `pytest` pass.
- [ ] Frontend states: loading, empty, error, offline.
- [ ] Accessibility: keyboard, screen reader, 360px, reduced motion.
- [ ] Feature flag + kill switch.
- [ ] Metrics + logs; no PII in either.
- [ ] Safety review for any user content or new interaction surface.
- [ ] Docs: one paragraph on *why*, not just *what*.
- [ ] Rollback plan.

---

## 13. The discipline

The fastest way to fail this project is to try to build the whole blueprint in the launch slice.
The second fastest is to build a generic chat app and never add the things that make it Chatter.

The sequence is deliberate:

1. **Make chat safe and reliable.** (Phase A)
2. **Make matching feel personal.** (Phase B)
3. **Make it fun to come back.** (Phase C)
4. **Make expression and trust worth paying for.** (Phase D)
5. **Make it deep enough to stay.** (Phase E)
6. **Then scale.** (Phase F)

One block per session. One acceptance test at a time. Ship the slice, learn, then earn the right to
build the rest.
