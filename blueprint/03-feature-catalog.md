# 03 — Feature catalog

**How to read this:** every feature gets an ID, a phase, and a priority.

- **P0** = launch blocker. The product is not credible without it.
- **P1** = first 90 days. Retention, safety, and differentiation.
- **P2** = later. Scale, monetization depth, optional bets.
- **Phase** = the roadmap phase in [`10-roadmap.md`](10-roadmap.md) (0–5, then post-launch).

**AnimoChat?** = whether the feature exists on animochat.com (✅), partially (◐), or not (—).
**Today?** = whether any copy of Chatter has it now.

---

## 1. The gap in one table

| Area | AnimoChat | Chatter today | Target |
|---|---|---|---|
| Consent / 18+ | ✅ | ✅ | Keep, add age assurance |
| Anonymous session | ✅ | ✅ | Keep, add optional passkey |
| 1:1 text chat | ✅ | Partial (`chatter2`) | P0 |
| Matching | ✅ | Partial | P0 |
| Interests / hobbies | — (only school pool) | ❌ | **P0 — our differentiator** |
| Gender preference / safe lane | — (only pool) | ❌ | **P0 — our differentiator** |
| Coarse location | — (PH only) | ❌ | P1 |
| Connections | ✅ | ❌ | P1 |
| Positive tags / ratings | — | ❌ | **P1 — our differentiator** |
| Streaks | ✅ | ❌ | P1 |
| Themes / customization | ✅ Pro | Partial tokens | P1 |
| Games | ✅ | ❌ | P1 |
| Couple rooms | — (group UNO only) | ❌ | **P2 — our differentiator** |
| Stories / dark romance | — | ❌ | P2 |
| Echoes / Freedom Wall | ✅ | ❌ | P1 |
| Photos + object storage | ✅ wall images | ❌ | P1 |
| Voice notes | ✅ Pro | ❌ | P2 |
| Live voice | ✅ Pro | ❌ | P2 |
| Pro subscription | ✅ | ❌ | P2 |
| Moderation dashboard | Partial | ❌ | P0/P1 |
| Object storage | ✅ | ❌ | P1 |
| Observability | Unknown | ❌ | P0 |
| Payments | ✅ | ❌ | P2 |

---

## 2. Identity and onboarding (IDN)

Goal: a user can start a chat in under 60 seconds, but can become a "regular" over time without
giving up anonymity.

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| IDN-01 | 18+ age gate + terms/privacy/safety | Legal + trust | 0 | P0 | ✅ | ✅ |
| IDN-02 | Temporary display name with suggestions | Low pressure, self-expression | 0 | P0 | ✅ | Partial (generated) |
| IDN-03 | Display-name filter (no sexual/contact handles) | Safer first impression | 1 | P0 | ✅ | ❌ |
| IDN-04 | Generated illustrated avatar | Identity without a face | 1 | P0 | ◐ (Litmatch) | ❌ |
| IDN-05 | Avatar customization (hair, color, accessory) | Play + ownership | 1 | P1 | ◐ | ❌ |
| IDN-06 | Vibe card: 3–5 trait chips | Fast self-presentation | 1 | P0 | — | ❌ |
| IDN-07 | Interest picker (10–15 taxonomy groups) | Better matches, icebreakers | 1 | P0 | — | ❌ |
| IDN-08 | "Here for" intent: chat / vent / flirt / game / deep talk / language | Sets expectations | 1 | P0 | — | ❌ |
| IDN-09 | Mood check-in: cozy / chaotic / flirty / low / hype | Match energy | 1 | P1 | — | ❌ |
| IDN-10 | Gender identity (self-reported, optional display) | Matching + safety | 1 | P0 | ◐ | ❌ |
| IDN-11 | Looking-for preference (women / men / nonbinary / everyone) | Consentful matching | 1 | P0 | ◐ | ❌ |
| IDN-12 | "Open to fallback" toggle | Avoid empty queues | 1 | P0 | — | ❌ |
| IDN-13 | Age band (18–20, 21–24, 25–29, 30+) | Compatibility, no exact age | 1 | P1 | — | ❌ |
| IDN-14 | Language(s) + preferred chat language | Global reach | 1 | P1 | ◐ | ❌ |
| IDN-15 | Coarse location: city / campus, opt-in | Local relevance | 2 | P1 | ◐ (PH only) | ❌ |
| IDN-16 | Boundaries card: no flirting / no NSFW / no personal questions | Consent before chat | 1 | P0 | — | ❌ |
| IDN-17 | Optional passkey / email magic link | Keep connections across devices | 2 | P1 | ◐ (Google) | ❌ |
| IDN-18 | Anonymous recovery code | Recover identity without email | 2 | P2 | — | ❌ |
| IDN-19 | Profile privacy: hide gender/location/interests | Control | 2 | P1 | ◐ | ❌ |
| IDN-20 | "Incognito" mode (no wall/profile presence) | Safety | 2 | P1 | — | ❌ |
| IDN-21 | Onboarding safety quiz (3 taps) | Teach consent/report | 1 | P1 | ◐ | ❌ |
| IDN-22 | Accessibility preferences (font size, reduced motion) | Inclusion | 2 | P1 | — | ❌ |
| IDN-23 | Profile song / anthem | Self-expression | 2 | P2 | ◐ (Monkey) | ❌ |
| IDN-24 | Pronouns chip (optional) | Respect | 1 | P1 | — | ❌ |
| IDN-25 | "First time here" badge + gentle onboarding | New-user retention | 1 | P1 | — | ❌ |

### Onboarding flow (target)

1. **Gate:** age 18+ + terms + privacy. No account.
2. **Name:** suggest 3 playful names; allow custom; filter.
3. **Vibe:** pick 3 trait chips + mood.
4. **Interests:** pick 3–5 from a visual grid.
5. **Intent:** what are you here for? (multi-select)
6. **Match preferences:** gender + looking-for + fallback + boundaries.
7. **Optional:** avatar, age band, city, language.
8. **Landing:** "Find someone" or "Play first".

Every step is skippable except the gate. The whole flow is under 60 seconds; the user can edit
later. A "quick start" button uses smart defaults for people who hate onboarding.

---

## 3. Matching (MAT)

Goal: the right person, fast, without lying about who is available.

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| MAT-01 | Longest-waiting queue | Fairness | 1 | P0 | ✅ | ❌ |
| MAT-02 | Interest compatibility score | Better conversation | 1 | P0 | — | ❌ |
| MAT-03 | Intent compatibility | Avoid mismatched expectations | 1 | P0 | — | ❌ |
| MAT-04 | Mutual gender preference filter | Consent + safety | 1 | P0 | ◐ | ❌ |
| MAT-05 | Women-safe lane / priority boost | Safety + supply | 1 | P0 | — | ❌ |
| MAT-06 | First-time-user boost | Good first experience | 1 | P1 | — | ❌ |
| MAT-07 | Fallback expansion after timeout | Avoid empty queue | 1 | P0 | — | ❌ |
| MAT-08 | Coarse proximity bucket | Local relevance | 2 | P1 | ◐ | ❌ |
| MAT-09 | Language match / translation later | Global | 2 | P1 | ◐ | ❌ |
| MAT-10 | Game-first queue | Shy users, fun | 2 | P1 | — | ❌ |
| MAT-11 | Mood/energy match | Vibe fit | 1 | P1 | — | ❌ |
| MAT-12 | "Surprise me" vs "Pick my vibe" | Control vs serendipity | 1 | P1 | — | ❌ |
| MAT-13 | Requeue priority after a good chat | Fairness | 2 | P1 | — | ❌ |
| MAT-14 | Anti-serial-skipper cooldown | Protect matches | 2 | P1 | — | ❌ |
| MAT-15 | Blocklist both directions | Safety | 1 | P0 | ✅ | Protocol |
| MAT-16 | Match timeout / no-show handling | Honesty | 1 | P0 | — | ❌ |
| MAT-17 | Estimated wait + queue position | Trust | 1 | P1 | ✅ | ❌ |
| MAT-18 | "Match again" with same person (mutual) | Chemistry | 2 | P2 | — | ❌ |
| MAT-19 | Second Chance / missed connections | Serendipity | 3 | P2 | — | ❌ |
| MAT-20 | Campus/city circles | Density + trust | 2 | P1 | ✅ (school pool) | ❌ |
| MAT-21 | Group room matching (4–8) | Party | 3 | P2 | ◐ (UNO) | ❌ |
| MAT-22 | Couple room matching (2+2) | Couple growth | 3 | P2 | — | ❌ |
| MAT-23 | Skill-bucket matching for games | Fair play | 3 | P2 | — | ❌ |
| MAT-24 | Match quality feedback loop (tags) | Better future matches | 2 | P1 | — | ❌ |
| MAT-25 | Fairness dashboard + gender-balance monitor | Ops | 2 | P1 | — | ❌ |

### Matching algorithm (target)

Hard filters:

1. not blocked (either direction);
2. both 18+ (enforced at gate);
3. mutual gender preference (if both set one);
4. language overlap (or translation enabled);
5. mode / room type matches;
6. safety flags (banned, restricted, reported);
7. age band overlap (if both opted in).

Soft score (weighted, configurable):

```
score =
  0.30 * interest_overlap        # weighted Jaccard, rare interests count more
+ 0.20 * intent_match            # vent↔vent, flirt↔flirt, game↔game
+ 0.15 * mood_fit                # cozy↔cozy, chaotic↔chaotic, etc.
+ 0.15 * wait_time_norm          # longest waiter gets a boost
+ 0.10 * proximity_bucket        # same city > same region > global
+ 0.05 * language_match
+ 0.05 * new_user_boost
+ safety_priority_bonus          # women-safe lane / first-timers
- penalties                     # serial skipper, recent report, mismatch
```

The matcher should not be a black box. Show a simple "why you matched" line:
`You both like indie music, horror films, and 2am talks.` Transparency builds trust and gives an
instant icebreaker.

### Female-first / safety-weighted matching (the user's ask)

This is the most sensitive matching decision. The design:

1. Every user sets `looking_for` (women / men / nonbinary / everyone) and `open_to_fallback`.
2. The matcher always respects mutual preference first. It never matches someone who said
   "women only" with a man.
3. Women (and optionally nonbinary users) can opt into a **Safe Lane**:
   - priority in the queue;
   - matched only with users who have no recent reports and a positive-vibe history;
   - optional "women only" pool;
   - never shown to users who have been blocked by women repeatedly.
4. If a user chooses "women first, then everyone" and no mutual match exists after `T` seconds,
   the matcher expands to everyone **only if** the user opted into fallback.
5. First-time users get a one-time priority boost so their first chat is not a 4-minute wait.
6. The queue is honest: show "~40s" or "quiet right now — try a game or the wall", never a fake
   "matching..." spinner for minutes.
7. Never create fake profiles, bots, or "ghost" matches to balance supply. If the pool is thin,
   say so and offer alternatives.

**Why this is better than a crude "female priority" rule:** it protects women without making
nonbinary users second-class, it never overrides consent, and it is transparent. It also improves
the male experience: men who behave well get matched faster because they are not filtered out.

### Location (the user's ask)

- **Do not use GPS at launch.** Use one of:
  - user-selected city / campus;
  - IP-based city (coarse, cached, never stored raw);
  - optional browser geolocation rounded to a 25 km grid, only with explicit permission.
- Display buckets: `Same city`, `Within 50 km`, `Same region`, `Anywhere`.
- Never display distance in metres, a map, a neighbourhood, or a live location.
- "Nearby" is opt-in on both sides. If either side opts out, no proximity is used.
- No location history. Store the bucket, not the coordinates.
- A "Ghost mode" hides location entirely.

---

## 4. Conversation (CHT)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| CHT-01 | Realtime 1:1 text chat | Core | 0 | P0 | ✅ | ✅ (chatter2) |
| CHT-02 | Typing indicator | Presence | 0 | P0 | ✅ | Partial |
| CHT-03 | Online / offline presence with grace | Trust | 0 | P0 | ✅ | Partial |
| CHT-04 | Reconnect + replay within 30s | Reliability | 0 | P0 | ✅ | Partial |
| CHT-05 | Skip / leave / end | Control | 0 | P0 | ✅ | Partial |
| CHT-06 | Idempotent send (`client_msg_id`) | No duplicates | 0 | P0 | — | Partial |
| CHT-07 | Message length limit + plain text | Safety | 0 | P0 | ✅ | ✅ |
| CHT-08 | Link / contact-info detection | Anti-scam, anti-doxx | 1 | P0 | ✅ | ❌ |
| CHT-09 | Icebreaker deck (mood/intent) | Starts conversation | 1 | P0 | ✅ | ✅ v1: 36 prompts, 3 tones |
| CHT-10 | "Conversation CPR" prompt when quiet | Reduces dead chats | 2 | P1 | — | ❌ |
| CHT-11 | GIFs / stickers | Expression | 2 | P1 | ✅ Pro | ❌ |
| CHT-12 | Emoji reactions | Lightweight | 2 | P1 | ✅ | ❌ |
| CHT-13 | Reply / quote | Clarity | 2 | P1 | — | ❌ |
| CHT-14 | Unsend within 30s | Mistake recovery | 2 | P1 | — | ❌ |
| CHT-15 | Edit within 2 minutes | Mistake recovery | 2 | P2 | — | ❌ |
| CHT-16 | Translate message | Global | 3 | P2 | ◐ | ❌ |
| CHT-17 | Voice notes | Intimacy | 3 | P2 | ✅ Pro | ❌ |
| CHT-18 | Live voice call | High-bandwidth | 4 | P2 | ✅ Pro | ❌ |
| CHT-19 | Photo unlock (consent + threshold) | Trust | 3 | P1 | ✅ | ❌ |
| CHT-20 | Disappearing messages | Privacy | 3 | P2 | — | ❌ |
| CHT-21 | Chat themes per conversation | Play | 2 | P1 | ✅ Pro | ❌ |
| CHT-22 | "End kindly" preset messages | Anti-ghosting | 2 | P1 | — | ❌ |
| CHT-23 | Safety check-in ("Are you okay?") | Safety | 2 | P1 | — | ❌ |
| CHT-24 | Report/block from any message | Safety | 1 | P0 | ✅ | Protocol |
| CHT-25 | Conversation summary / "what you missed" | Reconnect | 3 | P2 | — | ❌ |

---

## 5. Social graph and retention (SOC)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| SOC-01 | Mutual connection request (Add friend) | Keep the good ones | 2 | P1 | ✅ | ❌ |
| SOC-02 | Connection inbox (accept / decline / later) | Control | 2 | P1 | ✅ | ❌ |
| SOC-03 | Connection limits (free 3 / Pro 20) | Meaningful, not a follower count | 2 | P1 | ✅ (1/10) | ❌ |
| SOC-04 | Fresh chat with a connection anytime | Recurrence | 2 | P1 | ✅ | ❌ |
| SOC-05 | Connection nickname + private note | Memory | 2 | P1 | — | ❌ |
| SOC-06 | Categories: gaming buddy / 2am talk / flirt / study | Organization | 2 | P1 | — | ❌ |
| SOC-07 | Pin / mute / remove connection | Control | 2 | P1 | ◐ | ❌ |
| SOC-08 | Shared streak | Ritual | 2 | P1 | ✅ | ❌ |
| SOC-09 | Streak savers / repair | Forgiveness | 2 | P1 | ✅ | ❌ |
| SOC-10 | Streak Garden / pet | Delight | 2 | P1 | — | ❌ |
| SOC-11 | Orbit view (visual social graph) | Cozy overview | 2 | P2 | — | ❌ |
| SOC-12 | Shared games history / result cards | Memory | 2 | P1 | ✅ | ❌ |
| SOC-13 | Memory jar / shared timeline | Couple/friend depth | 3 | P2 | — | ❌ |
| SOC-14 | "Thinking of you" nudge | Low-effort contact | 2 | P2 | — | ❌ |
| SOC-15 | Offline messages | Recurrence | 2 | P1 | ✅ | ❌ |
| SOC-16 | Read receipts (opt-in) | Clarity | 2 | P2 | — | ❌ |
| SOC-17 | Connection request privacy (no unsolicited DMs) | Safety | 2 | P0 | ✅ | ❌ |
| SOC-18 | Spark: mutual "would talk again" | Chemistry | 2 | P1 | — | ❌ |
| SOC-19 | Second Chance / missed connections | Serendipity | 3 | P2 | — | ❌ |
| SOC-20 | Friend referral quest | Growth | 3 | P2 | — | ❌ |
| SOC-21 | Group rooms (4–8) | Party | 3 | P2 | ◐ | ❌ |
| SOC-22 | Couple room | Relationship depth | 3 | P2 | — | ❌ |
| SOC-23 | Couple vs Couple room | Growth loop | 4 | P2 | — | ❌ |
| SOC-24 | Contact export (GDPR) | Trust | 3 | P1 | ◐ | ❌ |
| SOC-25 | Delete connection + data | Trust | 2 | P1 | ✅ | ❌ |

### Positive vibe tags (the user's ask)

After a chat, both users can optionally answer:

- **Would you talk again?** Yes / No / Not sure.
- **Pick up to 2 vibe stamps:** Funny, Great listener, Wholesome, Chaotic good, Deep, Calm,
  Bold, Game master, Flirty (only if both opted into flirty mode), Interesting, Kind.

Rules:

- A tag is **positive only**. There is no "bad" public tag.
- Tags appear on the Vibe Card as small stamps, max 3, with a count.
- The person rated is **not notified** of individual ratings.
- Ratings are eligible only if the chat lasted ≥3 minutes and both sent ≥5 messages.
- One rating per match; can't rate after a report/block.
- Tags decay after 90 days; old tags don't define you forever.
- Negative feedback goes to moderation, not public display.
- Collusion/brigading detection: rate limits, account age, trust weighting, sampling.
- No star average, no "hotness", no public ranking.

Why not star ratings: retaliation, gender skew, harassment, and the "rate me" economy. Positive
stamps are playful, aspirational, and safer.

---

## 6. Play: games, stories, couples (GAM)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| GAM-01 | Game engine (server-authoritative) | Fairness | 2 | P1 | ✅ | ❌ |
| GAM-02 | Game invite / accept / decline | Consent | 2 | P1 | ✅ | ❌ |
| GAM-03 | This or That | Gentle icebreaker | 2 | P1 | ✅ | ❌ |
| GAM-04 | Would You Rather | Fun, revealing | 2 | P1 | ✅ | ❌ |
| GAM-05 | 2 Truths & a Lie | Curiosity | 2 | P1 | ✅ | ❌ |
| GAM-06 | Red Flag / Green Flag | Values | 2 | P1 | ✅ | ❌ |
| GAM-07 | Connect 4 | Quick head-to-head | 2 | P1 | ✅ | ❌ |
| GAM-08 | Draw & Guess | Creativity | 2 | P1 | ✅ | ❌ |
| GAM-09 | Memory duel | Focus | 2 | P1 | ✅ | ❌ |
| GAM-10 | UNO (2-player) | Familiar fun | 3 | P2 | ✅ | ❌ |
| GAM-11 | Trivia duel | Competition | 3 | P2 | — | ❌ |
| GAM-12 | Word duel | Language | 3 | P2 | — | ❌ |
| GAM-13 | Emoji charades | Playful | 3 | P2 | — | ❌ |
| GAM-14 | Truth or Dare (consent tiers) | Flirty/spicy | 3 | P2 | ✅ Pro | ❌ |
| GAM-15 | Never Have I Ever | Social | 3 | P2 | — | ❌ |
| GAM-16 | Most Likely To | Group | 3 | P2 | — | ❌ |
| GAM-17 | Hot Takes / Unpopular Opinions | Debate | 3 | P2 | — | ❌ |
| GAM-18 | Story Spine (co-op story) | Creativity | 3 | P2 | — | ❌ |
| GAM-19 | Co-op escape room | Teamwork | 3 | P2 | — | ❌ |
| GAM-20 | Mafia / Spyfall / Codenames | Party | 4 | P2 | — | ❌ |
| GAM-21 | Couple: How Well Do You Know Me | Couple depth | 3 | P2 | — | ❌ |
| GAM-22 | Couple: Date Builder / Bucket List | Future talk | 3 | P2 | — | ❌ |
| GAM-23 | Couple: Memory Lane | Shared history | 3 | P2 | — | ❌ |
| GAM-24 | Couple: Relationship Weather | Check-in | 3 | P2 | — | ❌ |
| GAM-25 | Couple: Co-op Escape | Teamwork | 4 | P2 | — | ❌ |
| GAM-26 | Couple vs Couple game night | Growth | 4 | P2 | — | ❌ |
| GAM-27 | Interactive romance story (solo) | Retention | 3 | P2 | — | ❌ |
| GAM-28 | Co-op romance/mystery story | Shared experience | 4 | P2 | — | ❌ |
| GAM-29 | Dark Romance story (18+, warnings) | Niche | 4 | P2 | — | ❌ |
| GAM-30 | Game-first matching | Shy users | 2 | P1 | — | ❌ |
| GAM-31 | Rematch | Fun | 2 | P1 | ✅ | ❌ |
| GAM-32 | Seasonal games / events | FOMO | 3 | P2 | ✅ | ❌ |
| GAM-33 | Tournament / leaderboard | Competition | 4 | P2 | — | ❌ |
| GAM-34 | Spectator mode | Community | 4 | P2 | ◐ | ❌ |
| GAM-35 | Game result card in chat | Memory | 2 | P1 | ✅ | ❌ |

Detailed game design in [`05-games-stories-couples.md`](05-games-stories-couples.md).

---

## 7. Community: Echoes / Freedom Wall (COM)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| COM-01 | Anonymous text posts | Vent / confess / share | 2 | P1 | ✅ | ❌ |
| COM-02 | Post categories: confession / rant / shout-out / question / poll / dedication | Structure | 2 | P1 | ✅ | ❌ |
| COM-03 | Human review before publish | Safety | 2 | P0 | ✅ | ❌ |
| COM-04 | Replies | Conversation | 2 | P1 | ✅ | ❌ |
| COM-05 | Reactions | Lightweight | 2 | P1 | ✅ | ❌ |
| COM-06 | Polls | Engagement | 2 | P1 | ✅ | ❌ |
| COM-07 | Song dedications (text + link) | Emotion | 2 | P2 | ✅ | ❌ |
| COM-08 | Image attachments (moderated) | Expression | 3 | P2 | ✅ | ❌ |
| COM-09 | Search / tags / trending | Discovery | 3 | P2 | ◐ | ❌ |
| COM-10 | Local / campus filter | Relevance | 2 | P1 | ◐ | ❌ |
| COM-11 | "Burn after 24h" posts | Ephemeral | 2 | P2 | — | ❌ |
| COM-12 | Anonymous advice exchange | Help | 3 | P2 | — | ❌ |
| COM-13 | Compliment chain | Positivity | 2 | P1 | — | ❌ |
| COM-14 | Daily prompt | Habit | 2 | P1 | — | ❌ |
| COM-15 | Missed connections | Serendipity | 3 | P2 | — | ❌ |
| COM-16 | Report post | Safety | 2 | P0 | ✅ | ❌ |
| COM-17 | Author self-delete | Control | 2 | P1 | ◐ | ❌ |
| COM-18 | Instant post (paid, logged) | Speed | 4 | P2 | ✅ | ❌ |
| COM-19 | Loudspeaker / pinned post (paid) | Visibility | 4 | P2 | ✅ | ❌ |
| COM-20 | Moderation transparency note | Trust | 3 | P2 | — | ❌ |
| COM-21 | Content warnings / spoiler blur | Safety | 2 | P1 | — | ❌ |
| COM-22 | Emergency resources card | Safety | 2 | P0 | ✅ | ❌ |

Wall rules:

- Every top-level post is reviewed before publication.
- Replies/reactions can be post-moderated with fast filters.
- No PII, no doxxing, no sexual content involving minors, no scams.
- Images go through the same media pipeline as chat photos.
- "Instant post" is a paid convenience, still rules-enforced, and logged for audit.
- Authors can delete their own posts; moderators can remove with a reason.
- Public posts may be indexed only if the author opts in; default noindex for personal vents.

---

## 8. Expression and customization (EXP)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| EXP-01 | Theme tokens (cream/pink/mint) | Brand | 0 | P0 | ✅ | ✅ |
| EXP-02 | Theme Studio: Strawberry Milk, Midnight Rose, Matcha, Peach, Cyber, Dark Romance | Girls love customization; identity | 2 | P1 | ✅ Pro | ❌ |
| EXP-03 | Chat background / wallpaper | Personal space | 2 | P1 | ✅ Pro | ❌ |
| EXP-04 | Custom chat bubble style | Self-expression | 2 | P2 | ◐ | ❌ |
| EXP-05 | Avatar frames | Status | 2 | P1 | — | ❌ |
| EXP-06 | Sticker packs | Expression | 2 | P1 | ✅ Pro | ❌ |
| EXP-07 | Animated emoji / reactions | Play | 2 | P2 | ◐ | ❌ |
| EXP-08 | Profile song / anthem | Identity | 2 | P2 | ◐ | ❌ |
| EXP-09 | Mood ring / aura | Status | 2 | P1 | — | ❌ |
| EXP-10 | Chat pet / mascot | Delight + retention | 2 | P1 | — | ❌ |
| EXP-11 | Soundscapes (rain, cafe, fire) | Ambience | 3 | P2 | — | ❌ |
| EXP-12 | Seasonal cosmetics | FOMO | 3 | P2 | ✅ | ❌ |
| EXP-13 | Unlockable themes via kindness/games | Earned status | 3 | P2 | — | ❌ |
| EXP-14 | Accessibility themes (high contrast, dyslexia font) | Inclusion | 2 | P1 | — | ❌ |
| EXP-15 | Shareable Vibe Card / Chat Wrapped | Growth | 3 | P2 | — | ❌ |
| EXP-16 | Custom status ("studying", "2am thoughts") | Presence | 2 | P1 | ◐ | ❌ |
| EXP-17 | Pronouns + identity chips | Respect | 1 | P1 | — | ❌ |
| EXP-18 | Profile privacy controls | Safety | 2 | P1 | ◐ | ❌ |
| EXP-19 | No-face avatar builder | Inclusion | 1 | P1 | — | ❌ |
| EXP-20 | Hand-drawn sticker commissions / creator marketplace | Community + revenue | 5 | P2 | — | ❌ |

---

## 9. Safety and trust (SAF)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| SAF-01 | 18+ gate + terms | Legal | 0 | P0 | ✅ | ✅ |
| SAF-02 | Age assurance vendor (estimation) | Minors | 3 | P1 | ◐ (Yubo) | ❌ |
| SAF-03 | Report from chat/wall/profile | Safety | 1 | P0 | ✅ | Protocol |
| SAF-04 | Block both directions | Safety | 1 | P0 | ✅ | Protocol |
| SAF-05 | Context snapshot on report | Evidence | 1 | P0 | ✅ | ❌ |
| SAF-06 | Human review queue + SLA | Action | 2 | P0 | ✅ | ❌ |
| SAF-07 | Appeals | Fairness | 2 | P1 | ✅ | ❌ |
| SAF-08 | Bans: 24h / permanent / device-level | Deterrence | 2 | P0 | ✅ | ❌ |
| SAF-09 | Ban evasion detection (privacy-preserving) | Safety | 3 | P1 | ◐ | ❌ |
| SAF-10 | Display-name filter | Safety | 1 | P0 | ✅ | ❌ |
| SAF-11 | Spam / scam filter | Safety | 1 | P0 | ✅ | ❌ |
| SAF-12 | Link / contact-info redaction | Anti-doxx | 1 | P0 | ✅ | ❌ |
| SAF-13 | Romance scam / sextortion warnings | Safety | 2 | P0 | ✅ guides | ❌ |
| SAF-14 | "Never send money" interstitial | Safety | 2 | P0 | ✅ | ❌ |
| SAF-15 | Photo consent + threshold + blur | Safety | 3 | P0 | ✅ | ❌ |
| SAF-16 | Image moderation (NSFW/CSAM) | Safety | 3 | P0 | ✅ (wall) | ❌ |
| SAF-17 | EXIF stripping + re-encode | Privacy | 3 | P0 | ✅ | ❌ |
| SAF-18 | Signed URLs + private buckets | Privacy | 3 | P0 | ✅ | ❌ |
| SAF-19 | Screenshot warning | Awareness | 2 | P1 | — | ❌ |
| SAF-20 | Eject / panic button | Safety | 1 | P0 | — | ❌ |
| SAF-21 | Safety Buddy / check-in timer | Offline safety | 3 | P2 | — | ❌ |
| SAF-22 | Women-safe lane | Safety | 1 | P0 | — | ❌ |
| SAF-23 | Female moderators / safety council | Trust | 2 | P1 | — | ❌ |
| SAF-24 | Aftercare screen after spicy games | Safety | 3 | P1 | — | ❌ |
| SAF-25 | Content warnings / consent tiers | Safety | 2 | P1 | ◐ | ❌ |
| SAF-26 | Self-harm detection + resources | Safety | 2 | P0 | ✅ | ❌ |
| SAF-27 | CSAM hash matching + NCMEC escalation | Legal | 3 | P0 | ✅ | ❌ |
| SAF-28 | Law enforcement request process | Legal | 3 | P1 | — | ❌ |
| SAF-29 | Transparency report | Trust | 4 | P2 | — | ❌ |
| SAF-30 | Security: CSP, CSRF, rate limits, secrets | Baseline | 0 | P0 | — | Partial |
| SAF-31 | Device/session management | Account safety | 3 | P1 | — | ❌ |
| SAF-32 | Scam shield AI classifier | Safety | 3 | P1 | ◐ | ❌ |
| SAF-33 | Moderator dashboard + audit log | Ops | 2 | P0 | — | ❌ |
| SAF-34 | Emergency resources by country | Safety | 2 | P0 | ✅ | ❌ |
| SAF-35 | Privacy center: export/delete/withdraw | Trust | 2 | P1 | ◐ | Partial |
| SAF-36 | No-raw-IP / daily hash | Privacy | 0 | P0 | ✅ | ✅ |
| SAF-37 | Coarse location only | Privacy | 2 | P0 | ✅ (PH) | ❌ |
| SAF-38 | Incognito / ghost mode | Safety | 2 | P1 | — | ❌ |
| SAF-39 | Blocklist import? | No — privacy risk | — | — | — | — |
| SAF-40 | Age-appropriate crisis resources | Safety | 2 | P0 | ✅ | ❌ |

Full threat model in [`06-safety-privacy.md`](06-safety-privacy.md).

---

## 10. Monetization (MON)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| MON-01 | Pro subscription | Ad-free, perks | 4 | P2 | ✅ | ❌ |
| MON-02 | Extra connection slots | Utility | 4 | P2 | ✅ | ❌ |
| MON-03 | Theme packs | Cosmetics | 4 | P2 | ✅ | ❌ |
| MON-04 | Sticker packs | Cosmetics | 4 | P2 | ✅ | ❌ |
| MON-05 | Profile frames / pet skins | Cosmetics | 4 | P2 | — | ❌ |
| MON-06 | Gifts (rose, coffee, star) | Status/kindness | 4 | P2 | ✅ (Litmatch) | ❌ |
| MON-07 | Event pass / seasonal pass | Access | 5 | P2 | ◐ | ❌ |
| MON-08 | Instant wall post | Convenience | 4 | P2 | ✅ | ❌ |
| MON-09 | Loudspeaker / pinned post | Visibility | 4 | P2 | ✅ | ❌ |
| MON-10 | Priority matching | Convenience | 4 | P2 | ✅ | ❌ |
| MON-11 | Ads on wall/waiting only | Revenue | 4 | P2 | ✅ | ❌ |
| MON-12 | Cosmetics earned via kindness/games | Fairness | 4 | P2 | — | ❌ |
| MON-13 | Couple plan | Shared subscription | 5 | P2 | — | ❌ |
| MON-14 | Creator/ambassador revenue share | Community | 5 | P2 | — | ❌ |

**Monetization principles:**

- Never sell access to a human. Matching is free.
- Never put ads inside a 1:1 conversation.
- Cosmetics are cosmetic; no pay-to-win.
- No loot boxes. Direct purchase or clear bundles.
- Pro should feel like supporting a place you love, not a toll gate.
- Students get a verified discount; campus partnerships can subsidize.

---

## 11. Platform and operations (PLT)

| ID | Feature | User value | Phase | Pri | AnimoChat? | Today? |
|---|---|---|---|---|---|---|
| PLT-01 | PWA install + offline shell | App-like | 2 | P1 | ✅ | ❌ |
| PLT-02 | Web push notifications | Retention | 2 | P1 | ◐ | ❌ |
| PLT-03 | Email digests (optional) | Re-engagement | 3 | P2 | ◐ | ❌ |
| PLT-04 | Deep links / share cards | Growth | 3 | P2 | ◐ | ❌ |
| PLT-05 | Analytics (privacy-first) | Product learning | 1 | P0 | — | ❌ |
| PLT-06 | Feature flags | Safe rollout | 1 | P0 | — | ❌ |
| PLT-07 | Metrics + dashboards | Ops | 1 | P0 | — | ❌ |
| PLT-08 | Error tracking (Sentry) | Reliability | 1 | P0 | — | ❌ |
| PLT-09 | Tracing (OpenTelemetry) | Debugging | 2 | P1 | — | ❌ |
| PLT-10 | Status page | Trust | 3 | P1 | — | ❌ |
| PLT-11 | Backup / restore | Resilience | 1 | P0 | — | ❌ |
| PLT-12 | Load test (k6) | Capacity | 3 | P1 | — | ❌ |
| PLT-13 | Security scan (SAST/DAST/secrets) | Security | 1 | P0 | — | ❌ |
| PLT-14 | Accessibility CI (axe) | Inclusion | 2 | P1 | — | ❌ |
| PLT-15 | Visual regression tests | UI quality | 2 | P1 | — | ❌ |
| PLT-16 | Playwright E2E (two browsers) | Confidence | 1 | P0 | — | ❌ |
| PLT-17 | Moderation dashboard | Ops | 2 | P0 | — | ❌ |
| PLT-18 | Admin audit log | Accountability | 2 | P0 | — | ❌ |
| PLT-19 | On-call runbooks | Ops | 3 | P1 | — | ❌ |
| PLT-20 | GDPR export/delete UI | Trust | 2 | P1 | ◐ | ❌ |
| PLT-21 | Translation pipeline | Global | 3 | P2 | ◐ | ❌ |
| PLT-22 | Mobile apps (react-native) | Growth | 5 | P2 | ❌ | ❌ |
| PLT-23 | Creator/ambassador portal | Community | 5 | P2 | — | ❌ |

---

## 12. What to build first (the only 12 things that matter)

If we build only these, the product is already differentiated:

1. **CHT-01/02/03/04/05** — reliable realtime chat.
2. **MAT-01/02/04/05/07** — fair, compatible, safe matching.
3. **IDN-06/07/08/10/11/16** — vibe, interests, intent, gender, boundaries.
4. **CHT-09** — icebreakers that actually work.
5. **SAF-03/04/05/06/08** — report, block, evidence, human review, bans.
6. **GAM-01/02/03/04/07** — game engine + four games.
7. **SOC-01/02/04/08** — connections + shared streak.
8. **EXP-02/03** — themes that make the app feel personal.
9. **COM-01/02/03/04/05** — Echoes with human review.
10. **SOC-18** — Spark.
11. **SAF-15/16/17/18** — photo consent + moderation pipeline.
12. **PLT-05/06/07/16/17** — analytics, flags, E2E, moderation dashboard.

Everything else is amplification.
