# 04 — Identity, matching, and the social graph

This is the heart of the product. Chat is a commodity; **who you meet and why** is the moat.

---

## 1. Design principles

1. **Anonymous by default, persistent by choice.** A user can chat with only a cookie session.
   Keeping connections, streaks, and themes requires an upgrade path, never a real name.
2. **Consent is mutual and explicit.** Gender preference, flirting, photos, voice, and
   connections all require both sides. Silence is not consent.
3. **No performance metrics.** No followers, no public likes, no star ratings, no "hotness".
   Positive stamps only.
4. **Safety is a matching input.** Reports, blocks, and behavior affect who a user sees — not
   just who they report.
5. **Transparency beats mystery.** Show why a match happened, how long the wait is, and what a
   feature does with data.
6. **Local density beats global reach.** A fast match in one city is better than an empty global
   queue.
7. **No fake supply.** Never use bots, fake profiles, or ghost matches to pretend the pool is
   bigger.

---

## 2. Onboarding: 60 seconds to a conversation

### 2.1 The flow

| Step | Screen | Required? | Default |
|---|---|---|---|
| 0 | 18+ gate + terms/privacy | Yes | — |
| 1 | Display name | Yes | 3 suggestions |
| 2 | Vibe chips (pick 3) | Yes | Suggested from interests |
| 3 | Interests (pick 3–5) | Yes | Popular near you |
| 4 | Intent ("here for") | Yes | Chat |
| 5 | Match preferences (gender, looking-for, fallback) | Yes | Everyone / everyone / on |
| 6 | Boundaries (no flirting, no NSFW, no personal questions) | Optional | None |
| 7 | Avatar + age band + city + language | Optional | Generated avatar, no city |
| 8 | Ready | — | "Find someone" + "Play first" |

**Rules:**

- Every optional step has "Skip for now".
- A "Quick start" button uses defaults and drops the user into the queue.
- The user can edit everything later from the Vibe Card.
- Do not ask for email, phone, real name, birthday, or photo at onboarding.
- Age band is optional and coarse; never store an exact birthdate unless legally required.
- The display name filter runs on the server before the name is accepted.

### 2.2 Display names

- 2–24 characters, letters/numbers/spaces/emoji, no URLs, no contact handles, no sexual terms.
- Reserved words blocked (`admin`, `moderator`, `system`, brand names).
- Unicode normalization + confusable check to prevent impersonation.
- Suggest 3 playful options; allow custom.
- A refused name shows a friendly explanation and new suggestions; no penalty.
- Names are not unique; a short discriminator (e.g., `#42`) can disambiguate connections.

### 2.3 Vibe card

A compact card shown in a match intro, connection list, and (optionally) Echoes:

```
┌────────────────────────────────────┐
│  (avatar)  moonfox                 │
│  "chaotic good, 2am philosopher"   │
│  [Funny] [Deep] [Great listener]   │
│  Likes: indie music · horror · gym │
│  Here for: deep talk, games        │
│  Vibe: cozy · Language: EN         │
└────────────────────────────────────┘
```

- One-line bio, max 80 chars, moderated.
- Trait chips: max 3 visible.
- Interests: max 5 visible.
- Vibe stamps: max 3, positive only.
- No age, no city precision, no gender unless the user chooses to show it.

---

## 3. Identity model

### 3.1 Entities

| Entity | Purpose | Key fields |
|---|---|---|
| `anonymous_sessions` | Ephemeral device identity | id, token_hash, display_name, status, expires_at |
| `profiles` | Durable preferences and expression | id, session_id?, account_id?, display_name, bio, avatar_id, mood, intent, age_band, language, city_bucket, visibility flags |
| `profile_interests` | Interest tags | profile_id, interest_id, weight |
| `interests` | Taxonomy | id, slug, label, category, is_sensitive |
| `profile_traits` | Vibe chips | profile_id, trait_id |
| `match_preferences` | Who they want | profile_id, looking_for[], open_to_fallback, age_band_min/max, language[], max_distance_bucket, safe_lane |
| `boundaries` | Consent boundaries | profile_id, no_flirt, no_nsfw, no_personal_questions, no_voice, no_photos |
| `accounts` | Optional persistence | id, passkey/email_hash, created_at, status |
| `connections` | Mutual saved link | id, profile_a, profile_b, status, created_at, ended_at |
| `connection_requests` | One-way request | id, from_profile, to_profile, status, created_at |
| `vibe_ratings` | Post-chat rating | id, match_id, rater_profile, ratee_profile, would_again, created_at |
| `vibe_tags` | Positive stamps | rating_id, tag_id |
| `vibe_tag_counts` | Materialized counts | profile_id, tag_id, count, last_seen_at |
| `blocks` | Blocklist | blocker_id, blocked_id, created_at |
| `reports` | Moderation | id, reporter_id, reported_id, match_id, reason, details, status |
| `match_feedback` | Quality signals | match_id, profile_id, would_again, reasons |

### 3.2 Identity lifecycle

```
Cookie session (7 days)
   │ user wants connections/streak
   ▼
Upgrade to account (passkey or email magic link)
   │ link session to account
   ▼
Profile becomes durable (avatar, interests, tags, connections)
```

- The upgrade must not reveal the user's real name to others.
- Email is hashed for lookup, encrypted at rest if stored; never displayed.
- Passkeys are preferred: no password, phishing-resistant, no email required.
- A recovery code (12 words or a long random string) is an alternative for users who refuse email.
- If the account is deleted, connections are severed and messages/reports follow retention rules.

### 3.3 Privacy controls

- `show_gender`: on/off; default off in public cards, on in match preferences (mutual).
- `show_city`: off / city only; never coordinates.
- `show_interests`: on/off.
- `discoverable_on_wall`: on/off.
- `allow_connection_requests`: everyone / people I matched with / nobody.
- `allow_voice_notes`: everyone / connections / nobody.
- `allow_photos`: nobody / after threshold / connections.
- `incognito`: no wall presence, no "online now" broadcast, no profile view events.

---

## 4. Matching

### 4.1 Modes

| Mode | What it does | When |
|---|---|---|
| **Instant** | Longest-waiting compatible match | Default |
| **Vibe** | Uses interests + intent + mood weights | User chooses "match my vibe" |
| **Game-first** | Queue by game; play 60s; then chat | Shy users / game lovers |
| **Local** | Coarse city/campus bucket | Opt-in |
| **Slow Burn** | One message per hour/day; pen-pal | Later |
| **Group** | 4–8 people in a themed room | Later |
| **Couple** | 2 people in a private Duo Room | Later |
| **Couple vs Couple** | 4 people, game-night format | Later |

### 4.2 Queue implementation

Redis keys:

```
queue:{mode}:{pool}:{language}      ZSET  member=profile_id, score=enqueue_ts
queue:{mode}:{pool}:{language}:meta HASH  profile_id -> preference JSON (TTL)
presence:{profile_id}               STRING "1" EX 60
match:{profile_id}                  STRING match_id EX grace
```

Matching worker loop:

1. `ZPOPMIN` the oldest candidate from each compatible pool into a shortlist.
2. For each candidate pair, run hard filters and score.
3. Pick the highest-scoring pair above a threshold.
4. Acquire `SET lock:match:{a} NX EX 5` and `SET lock:match:{b} NX EX 5`.
5. Insert `matches` row with a DB unique partial index on active sessions.
6. Publish `queue.matched` to both via Redis pub/sub.
7. On DB unique violation, release locks and retry; never double-notify.

Fairness rules:

- Wait time is normalized so the oldest waiter always has a chance.
- A user cannot be matched twice concurrently.
- A user who skips more than N chats in 10 minutes gets a short cooldown.
- A user who is repeatedly reported is removed from the safe pool pending review.
- New users get a one-time boost; after 3 chats, normal fairness.

### 4.3 Interest taxonomy

Keep it small enough to pick in 30 seconds, broad enough to match:

- Music (indie, hip-hop, K-pop, classical, metal, lo-fi)
- Film & TV (horror, rom-com, anime, sci-fi, docs)
- Gaming (co-op, FPS, story, mobile, board games)
- Books & writing (fantasy, romance, poetry, fanfic)
- Art & design (drawing, photography, fashion, makeup)
- Sport & fitness (gym, running, football, cricket, dance)
- Food (cooking, baking, street food, coffee, tea)
- Travel & places (mountains, beaches, cities, backpacking)
- Tech (AI, coding, gadgets, startups)
- Campus & study (exams, hostel, clubs, careers)
- Night life (music, parties, quiet nights)
- Deep talk (philosophy, feelings, mental health, spirituality)
- Flirting & romance (dating, crush, breakup, love languages)
- Comedy & memes
- Animals & nature
- Astrology & mysticism (fun, not advice)
- Languages & culture
- Creativity (music, DIY, content)
- Social causes (climate, feminism, LGBTQ+, mental health)

Sensitive interests (mental health, sexuality, religion, politics) are opt-in and never shown
publicly without consent. Matching on them requires both sides to opt in.

### 4.4 Match score and explainability

- Score components are stored for debugging (not shown as a number).
- The UI shows a human sentence: `You both like horror films, indie music, and late-night talks.`
- If the overlap is low, say `A wildcard match — different vibes, same curiosity.`
- Never show a "compatibility %" that implies scientific certainty; a playful "vibe match" is okay.

### 4.5 Matching edge cases

| Case | Behaviour |
|---|---|
| No one in the pool | Show honest wait, suggest game queue, Echoes, or invite a friend |
| Partner disconnects before first message | Requeue both with priority; no penalty |
| Partner disconnects mid-chat | 30s grace, then end with `partner_lost`; requeue priority |
| Both skip at the same time | End once; both requeue; no double match |
| User blocks while queued | Remove from queue immediately |
| User reports while queued | Remove and restrict pending review |
| Redis down | Pause matching, show "matching paused", keep active chats alive |
| Postgres down | No new matches; active chat can continue if room state is in Redis; readiness 503 |
| Same user two tabs | New socket replaces old (4005); queue entry is single |
| Gender preference impossible | Show honest message after timeout; offer open pool if allowed |

---

## 5. Female-first and safety-weighted matching

### 5.1 What the user asked for

> "We will go priority: check for female priority; if no one is there, go for open — any male or
> female, anyone — automatic."

### 5.2 The honest design

We implement **mutual preference + safety priority + fallback**, not a global "women first"
switch that ignores consent.

- A user sets `looking_for`:
  - `women`, `men`, `nonbinary`, `everyone`, or a multi-select.
- A user sets `open_to_fallback`: if no mutual match exists after `T` seconds, expand to everyone.
- Women (and optionally nonbinary users) can enable **Safe Lane**:
  - priority queue position;
  - only matched with users who have no active reports and a positive-vibe history;
  - optional women-only pool;
  - male users who have been blocked by multiple women are excluded from the safe pool pending
    review.
- Men who behave well are not penalized; they benefit from a better pool.
- The system never labels a user as "female" publicly. Gender is self-reported and used only for
  matching. Verification is optional and private.

### 5.3 Why not a crude "female priority"

- It can pressure women into matches they did not choose.
- It makes nonbinary users invisible.
- It incentivizes fake female profiles.
- It does not fix the root problem: bad male behavior.

### 5.4 Cold-start supply

- Launch with campus ambassadors and women-led events.
- Offer a "bring a friend" invite that gives both users a cosmetic, not priority.
- Host women-only game nights and "safe lane" beta with a female moderator.
- Publish safety metrics; make safety a brand asset.
- Never advertise "lots of girls here" — it attracts the wrong crowd and feels unsafe.

---

## 6. Location without stalking

### 6.1 What we store

- `city_bucket` (e.g., `in:ka:bangalore`) selected by the user or derived from IP;
- `region_bucket` (e.g., `in:ka`);
- `distance_bucket` (`same_city`, `within_50km`, `same_region`, `anywhere`).

We do **not** store latitude/longitude, GPS, addresses, or a location history.

### 6.2 How it works

1. Onboarding: "Show me people near me?" → choose city from a list, or "Use my approximate
   location" (IP-based, no browser permission).
2. If the user allows browser geolocation, round to a 25 km grid **on the client**, send only the
   bucket, and discard the exact coordinates.
3. Matching uses the bucket only if both users opted in.
4. Display: `Same city` / `Within 50 km` / `Same region` — never metres.
5. "Ghost mode" removes location from matching and display.

### 6.3 Why this matters

Exact distance is a stalking vector, especially for women. A coarse bucket preserves the "someone
near me" feeling without enabling "she lives 800 m away". The product should say this out loud in
the safety center.

---

## 7. Positive vibe tags and reputation

### 7.1 The rating flow

After a chat ends (or after 10 minutes of inactivity), show a gentle card:

```
How was the vibe?
[ Would talk again ]  [ Not sure ]  [ No ]

Pick up to 2:
[Funny] [Great listener] [Wholesome] [Chaotic good]
[Deep] [Calm] [Bold] [Game master] [Kind] [Interesting]
```

- The card is optional and dismissible.
- The other person is never told what you picked.
- If both pick "would talk again", show **Spark** and offer a connection.
- If only one picks yes, nothing happens. No rejection notification. Ever.

### 7.2 Eligibility and anti-abuse

- Chat duration ≥3 minutes.
- Both users sent ≥5 messages.
- No report/block in the match.
- One rating per match.
- Rater account age ≥1 hour or ≥3 chats.
- Rate limit: max 20 ratings/day.
- Tags decay: counts use a 90-day half-life.
- Collusion detection: if two accounts rate each other repeatedly, down-weight.
- Moderators can remove tags from a profile after a verified report.
- No free-text public tags; only the taxonomy.

### 7.3 Display

- Max 3 stamps on the Vibe Card, ordered by recency × count.
- A subtle `12 stamps` count, not a leaderboard.
- No "rating: 4.8/5".
- No "most rated" list.
- Tags are hidden in incognito mode.

### 7.4 Why positive-only

- Star ratings create retaliation and gender bias.
- Public negatives turn a profile into a target.
- Positive stamps reward behavior we want: humor, listening, kindness, play.
- Negative behavior is handled by moderation, not crowds.

---

## 8. Spark and Second Chance

### 8.1 Spark

- Both `would_again = true` → `spark.created` event.
- UI: "You both felt it. Add each other?"
- If one accepts and the other declines, no notification.
- Spark expires after 7 days if not acted on.

### 8.2 Second Chance (missed connections)

- A user can post an anonymous note: "We talked about horror films at 2am; you said you were from
  Pune. If you see this, claim it."
- The post is moderated like Echoes.
- Another user can "claim" it by answering a secret detail (set by the author at post time, never
  shown publicly).
- If the claim matches, both get a private reconnect room.
- Rate limit: 1 active note per user per week.
- No personal details in the public note; the secret detail is hashed.

This is a viral, romantic feature that costs little to build and gives the app stories.

---

## 9. Connections

### 9.1 Rules

- Either person can request; the other must accept.
- A connection is mutual and symmetric.
- Free: 3 active connections; Pro: 20.
- If the recipient's list is full, show "their list is full" — not a rejection.
- Connections see only the display name, avatar, and shared history the user chooses.
- No real name, email, phone, or social handle is revealed.
- Either side can remove/block at any time; removal is immediate and silent.

### 9.2 Connection experience

- A private thread with offline messages.
- "Fresh chat" anytime; no random queue.
- Shared streak and shared game history.
- A small "memory" timeline: first chat, games played, stamps exchanged.
- Categories: `Gaming buddy`, `2am talk`, `Flirt`, `Study`, `Local`, `Other`.
- Nickname + private note ("met on Halloween, loves corgis").
- Pin, mute, archive.
- "Thinking of you" nudge (no read receipt by default).

### 9.3 Connection safety

- No unsolicited DMs from non-connections.
- Connection requests are rate-limited and can be disabled.
- If a connection is reported, the thread is frozen and evidence is snapshotted.
- Blocking severs the connection and prevents future matching.
- A "cooling-off" option: mute for 7 days without deleting.

---

## 10. Notifications and re-engagement

| Trigger | Channel | Default |
|---|---|---|
| Match found | in-app + push | on |
| Connection request | in-app + push | on |
| New message from connection | push | on |
| Streak at risk | push, quiet hours respected | on |
| Daily prompt | push | opt-in |
| Game invite | in-app | on |
| Echo reply/reaction | push | opt-in |
| Safety alert | in-app + email | always |
| Marketing | email/push | opt-in only |

Rules:

- Quiet hours 22:00–08:00 local, except safety.
- Max 3 pushes/day except direct messages.
- No "someone viewed your profile" notifications.
- No fake urgency ("your match is waiting!" when nobody is).
- Every notification links to a settings toggle.

---

## 11. Data model sketch (SQLAlchemy style)

```python
class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID | None] = mapped_column(ForeignKey("anonymous_sessions.id"))
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    display_name: Mapped[str] = mapped_column(String(32))
    bio: Mapped[str | None] = mapped_column(String(120))
    avatar_id: Mapped[str | None] = mapped_column(String(64))
    mood: Mapped[str | None] = mapped_column(String(16))
    intent: Mapped[str | None] = mapped_column(String(16))
    age_band: Mapped[str | None] = mapped_column(String(8))
    language: Mapped[str] = mapped_column(String(8), default="en")
    city_bucket: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

Constraints and indexes:

- `ix_profiles_session_id` unique when not null.
- `ix_profiles_city_bucket` for local pools.
- `ix_profiles_status`.
- CHECK on `status` (`active`, `paused`, `banned`, `deleted`).
- `vibe_tag_counts` composite PK `(profile_id, tag_id)`.
- `connections` unique `(least(a,b), greatest(a,b))` to prevent duplicates.
- `connection_requests` unique `(from_profile, to_profile, status)` where pending.
- `vibe_ratings` unique `(match_id, rater_profile)`.

---

## 12. Acceptance tests

- [ ] New user can complete onboarding in under 60 seconds and reach the queue.
- [ ] A user who sets `looking_for=women` is never matched with a man who set `looking_for=men`.
- [ ] A user with `open_to_fallback=false` is never expanded to an unwanted pool.
- [ ] Safe Lane users are matched ahead of non-safe users with similar wait time.
- [ ] A blocked pair is never matched again, in either direction.
- [ ] A user cannot be in two active matches at once (DB + Redis guard).
- [ ] Match score explanation matches the actual interests used.
- [ ] Location is never more precise than `same_city`.
- [ ] Rating is rejected for a 1-minute chat.
- [ ] A one-sided "would talk again" produces no notification.
- [ ] A mutual "would talk again" creates a Spark offer.
- [ ] Connection request cannot be sent if the recipient disabled requests.
- [ ] Removing a connection frees a slot immediately.
- [ ] Deleting an account removes it from queues and severs connections.
