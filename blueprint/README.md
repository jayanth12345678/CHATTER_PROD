# Chatter Blueprint

> Anonymous 1:1 chat for young adults, built as a place to **meet, play, and come back** — not another Omegle clone.

This folder is the product and engineering plan for the next stage of Chatter.

**Decision update (2026-12-11):** `chatter2/` is now the canonical product repo. It is the most
complete working tree (realtime chat, matchmaking, presence, reconnect, reports/blocks,
onboarding, themes). `reference/` stays as the architecture/protocol reference. `chatter/` and
`chatter_2/` are frozen. The blueprint will move into `chatter2/docs/product/` after the repo has
CI and a remote.

**Status:** analysis + plan are complete. The first product increment — the Conversation Deck
(icebreakers) — is implemented in `chatter2`. See [`../HANDOFF.md`](../HANDOFF.md) for the current
state and next task.

---

## 1. The one-paragraph thesis

Chatter is an **18+ anonymous social playground**. A new user is in a real conversation in under
60 seconds, without a profile photo or real name. The product is built around three loops:

1. **The match loop:** onboard with a name, vibe and interests → get matched → break the ice with
   a prompt or a 60-second game → talk → rate the vibe positively → add each other or requeue.
2. **The connection loop:** mutual connections → shared streak → games, voice notes, couple rooms
   → a reason to return tomorrow.
3. **The community loop:** anonymous Echoes (the Freedom Wall) → reactions, replies, polls, song
   dedications → themed events → invite a friend.

The moat is not "random chat". Random chat is a commodity. The moat is **safety-weighted matching,
positive-only reputation, play-first conversation, and a social graph that stays anonymous**.

---

## 2. What the market already proves

| Product | What works | What we should not copy |
|---|---|---|
| **AnimoChat** | 18+ campus positioning, longest-wait matching, saved connections, streak savers, Freedom Wall, games, Pro | Small free-connection limit, paid priority, wall moderation queue that can be slow |
| **TwoStrangers** | Radical simplicity: no names, no history, one tap, text-only, Turnstile | No retention loop; nothing brings you back |
| **Yubo** | Swipes + interest tags + live rooms + games; "friends, not followers"; mandatory age verification | Video-first is expensive to moderate; live rooms are a separate product |
| **Litmatch** | Soul Game text match, 7-minute Voice Game, party rooms, gifts, avatars, feed | 13+ roots, pay-to-connect pressure, male-skewed supply |
| **Hoop** | Diamonds, daily check-ins, levels, photo verification, Snapchat bridge | Everything costs diamonds; weak interest matching |
| **Monkey** | Profile mood + song, swipe cards, video, Squad Chat, DMs | Video-first; safety and age enforcement are hard |
| **Discord / Reddit** | Communities around interests, recurring contact | Not anonymous, not 1:1, high effort to find a person |

**The gap:** nobody combines *anonymous 1:1 matching*, *positive-only reputation*, *game-first
icebreakers*, *couple/duo rooms*, and *coarse local circles* in one clean, safe product.

---

## 3. What exists today (short version)

| Copy | State | Verdict |
|---|---|---|
| `reference/` | Clean FastAPI skeleton: consent, anonymous session, health, envelope, 13 tests, no git | **Architecture and protocol reference.** No realtime, no matching, no chat UI. |
| `chatter/` | REST + Redis + WebSocket chat + matchmaking + room manager; 8 tests; no frontend | Frozen. Useful realtime test ideas only. |
| `chatter2/` | Full MVP: backend + polished React frontend + realtime + onboarding + themes + report dialog + Conversation Deck | **Canonical product repo.** This is where new features go. |
| `chatter_2/` | Almost empty / early scaffold | Archive. |

**Decision:** `chatter2/` is the product. Port any missing clean-architecture patterns into it
incrementally as files are touched; do not maintain two apps. Details and the revised
consolidation plan are in [`01-codebase-audit.md`](01-codebase-audit.md).

---

## 4. The ten pillars

| # | Pillar | What it means |
|---|---|---|
| 1 | **Identity** | Temporary name, illustrated avatar, vibe card, interests, intent, boundaries, optional passkey account |
| 2 | **Matching** | Longest-wait + compatibility; mutual gender preferences; safety-weighted priority; coarse local circles |
| 3 | **Conversation** | Text-first, typing, presence, reconnect, replay, icebreakers, translation later |
| 4 | **Play** | Server-authoritative games; conversation games, head-to-head, co-op, party, couple, after-dark |
| 5 | **Social graph** | Mutual connections, Spark, positive vibe tags, streaks, orbit view, fresh chats anytime |
| 6 | **Community** | Echoes wall: anonymous letters, confessions, polls, song dedications, moderated before publish |
| 7 | **Expression** | Themes, backgrounds, avatar frames, stickers, chat pets, soundscapes, profile songs |
| 8 | **Safety** | 18+ gate, women-safe lane, consent tiers, photo moderation, scam shield, report/block/appeal |
| 9 | **Monetization** | Pro subscription, cosmetics, gifts, event passes; never ads inside a conversation |
| 10 | **Platform** | PWA, push, accessibility, observability, payments, object storage, moderation dashboard |

---

## 5. The ten bets that make this different

1. **Vibe Card + positive-only tags.** No star ratings. After a good chat you can stamp
   `Funny`, `Great listener`, `Chaotic good`, `Deep`, `Flirty` (only in flirty mode). Negative
   feedback goes to moderation, never on a public profile. This protects women from revenge
   rating and gives shy people a reason to be proud.
2. **Game-first matching.** Choose a game, get matched with someone who also chose it, play 60
   seconds, then decide whether to keep chatting. The game is the icebreaker, not a side feature.
3. **Spark / Second Chance.** After a chat, both answer "would you talk again?" If both say yes,
   they connect. If only one says yes, nobody is told. A separate "missed connection" board lets
   people post an anonymous note and reconnect only if the other claims it with a secret detail.
4. **Duo Rooms + Couple Quest.** Two people get a private room with a theme, a daily question, a
   memory jar, mini-games, and a relationship-weather check-in. Couple-vs-couple game nights turn
   couples into a growth loop.
5. **Streak Garden.** A small visual garden/pet grows with daily meaningful chats. Miss a day and
   it wilts gently; streak savers and a friend can rescue it. No guilt-tripping notifications.
6. **Echoes.** An anonymous community wall for confessions, polls, shout-outs, song dedications,
   and "missed connections". Human-reviewed before publication. It gives people a reason to open
   the app even when they do not want a 1:1 chat.
7. **Safety Buddy + Eject.** A visible panic exit that ends the chat, blocks, reports, and shows a
   calming aftercare screen. A check-in timer can notify a trusted contact if the user is meeting
   someone offline (without sharing exact location).
8. **Chat Wrapped.** A private monthly recap: chats, games won, vibes received, kindest moment,
   connections, streak. Shareable as a beautiful card. This is the organic growth engine.
9. **Slow Burn + Time Capsule.** A pen-pal mode where messages arrive once a day, and a capsule
   that delivers a message to your future self or a connection months later. A counter-trend to
   infinite scrolling.
10. **Campus/City Circles.** Verified `.edu` or city-level pools. Coarse only ("same city",
    "within 50 km"), never exact. Local events and campus ambassadors solve the cold-start problem
    one community at a time.

---

## 6. What we will deliberately not build

- Exact GPS location, live location sharing, or "distance in metres".
- Public star ratings, follower counts, or a popularity leaderboard for people.
- AI girlfriends/boyfriends as the core product. AI is a social lubricant, not a replacement.
- Video chat at launch. Text + voice notes first; video is a later, expensive moderation problem.
- Pay-to-unlock messages, loot boxes, or pay-to-win games.
- Facial recognition, contact-book uploads, or ad-tech pixels inside chat.
- Any feature that requires minors. The product is 18+ and stays 18+.

---

## 7. Decisions needed before implementation

| # | Decision | Recommended default |
|---|---|---|
| D1 | Canonical repo | **Decided:** `chatter2/` is the product; `reference/` is the pattern library |
| D2 | Launch market | One city + 2–3 campuses, English + one local language |
| D3 | Identity persistence | Anonymous session by default; optional passkey/email magic link, never Google-only |
| D4 | Age assurance | 18+ self-declaration at launch; add age-estimation vendor before paid growth |
| D5 | Voice | Voice notes in phase 3; live calls in phase 5 with TURN + consent |
| D6 | Video | Post-launch only, with a separate safety review |
| D7 | Payments | Razorpay if India-first, Stripe if global; one provider at launch |
| D8 | Moderation | One human moderator + vendor classifiers at launch; 24h report SLA |
| D9 | Wall | Human review before publish; instant post is a paid, logged exception |
| D10 | Brand | Keep "Chatter" as working name; run a naming/trademark check before launch |

---

## 8. Reading order

| Doc | What it answers |
|---|---|
| [`01-codebase-audit.md`](01-codebase-audit.md) | What is actually implemented, what is duplicated, what to consolidate |
| [`02-market-and-competitors.md`](02-market-and-competitors.md) | AnimoChat feature inventory, market leaders, why youth are attracted |
| [`03-feature-catalog.md`](03-feature-catalog.md) | Every feature, priority, phase, and whether AnimoChat has it |
| [`04-identity-matching-social.md`](04-identity-matching-social.md) | Onboarding, interests, gender preference, female-first matching, location, tags, connections |
| [`05-games-stories-couples.md`](05-games-stories-couples.md) | Game catalog, Truth or Dare safety, dark romance stories, streaks, couple rooms |
| [`06-safety-privacy.md`](06-safety-privacy.md) | Threat model, 18+ gate, women safety, image moderation, scams, retention, compliance |
| [`07-architecture-delivery.md`](07-architecture-delivery.md) | Object storage, media pipeline, realtime, voice, payments, observability, testing |
| [`08-innovation-bets.md`](08-innovation-bets.md) | 56 out-of-box ideas ranked by impact and effort |
| [`09-ui-design-system.md`](09-ui-design-system.md) | Jellykit-inspired tokens, themes, screens, components, copy, accessibility |
| [`10-roadmap.md`](10-roadmap.md) | Phased execution, acceptance tests, metrics, risks, launch plan |
| [`11-cost-tiers.md`](11-cost-tiers.md) | Launch cheap on $0–25/month; premium voice/video/AI only after revenue |

---

## 9. The one metric that matters

**Weekly Meaningful Conversations (WMC):** a match where both people send at least 5 messages,
the chat lasts at least 3 minutes, and neither reports or blocks.

DAU is vanity. WMC measures whether two humans actually connected. Every feature in this
blueprint should be judged by whether it increases WMC without increasing reports per 1,000
chats. If a growth feature raises WMC but also raises harassment, it ships only with a matching
safety control.
