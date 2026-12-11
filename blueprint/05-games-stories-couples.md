# 05 — Games, stories, streaks, and couple rooms

Games are not a side quest. They are the answer to the hardest moment in the product: **the first
two minutes with a stranger**.

A prompt gives you something to say. A game gives you something to *do*. Doing something together
is how two strangers stop performing and start laughing.

---

## 1. Game design principles

1. **60-second ramp.** A new player must understand the game from one screen, without a tutorial.
2. **No dead time.** Turn timers, animations, and spectator prompts keep the room alive.
3. **Consent first.** Every game is an invite; declining is normal and never punished.
4. **Server-authoritative.** The client sends intents, never outcomes.
5. **Short by default.** 2–5 minutes. Long games are opt-in rematches.
6. **Talk-friendly.** The game should create conversation, not replace it.
7. **Spectator-safe.** A spectator must never see hidden information (cards, answers).
8. **Rematch in one tap.** If it was fun, go again.
9. **Content tiers.** Cozy → Flirty → After Dark. Both players must opt into a tier.
10. **Aftercare.** After a spicy game, show a calm screen: "How are you feeling? Need a break?"

---

## 2. Engine architecture

### 2.1 Core model

```python
class GameDefinition(Protocol):
    slug: str
    min_players: int
    max_players: int
    estimated_seconds: int
    content_tier: ContentTier  # cozy | flirty | after_dark
    def initial_state(self, players: list[Player], seed: bytes) -> GameState: ...
    def validate_move(self, state: GameState, player_id: UUID, move: Move) -> None: ...
    def apply_move(self, state: GameState, player_id: UUID, move: Move) -> GameState: ...
    def is_finished(self, state: GameState) -> bool: ...
    def public_state(self, state: GameState, viewer_id: UUID) -> dict: ...
```

### 2.2 State and concurrency

- `game_sessions` row in Postgres: `id`, `room_id`, `game_type`, `status`, `version`, `state_json`,
  `winner_id`, `created_at`, `updated_at`.
- Active state is cached in Redis for latency; Postgres is the source of truth.
- Every move includes the expected `version`. The server rejects stale moves with `STALE_STATE`.
- Use `SELECT ... FOR UPDATE` or an atomic compare-and-swap on version.
- Seed is generated server-side with `secrets.token_bytes(32)` and stored; replay is deterministic.
- Timers are server-side. The client countdown is cosmetic; the server enforces timeouts.
- Disconnect: the game pauses for the grace window; if the player does not return, the opponent
  can claim the win or leave without penalty.

### 2.3 Protocol additions

```text
game.create      {game_type, tier}
game.invite      {game_id, game_type, tier, invited_by}
game.accept      {game_id}
game.decline     {game_id}
game.move        {game_id, move, version}
game.state       {game_id, state, turn, version, deadline}
game.result      {game_id, outcome, scores, xp}
game.leave       {game_id}
game.rematch     {game_id}
```

Add these to `docs/protocol.md` **before** code, per the repo rules.

---

## 3. The game catalog

### 3.1 Conversation games (the icebreakers)

| Game | Players | Time | How it works | Why it works | Priority |
|---|---|---|---|---|---|
| **This or That** | 2 | 2 min | 10 either/or picks; both answer, then reveal | Low effort, high signal, lots to tease | P1 |
| **Would You Rather** | 2 | 3 min | 5 dilemmas; pick + defend | Reveals values through play | P1 |
| **2 Truths & a Lie** | 2 | 3 min | 3 rounds; guess the lie | Curiosity, storytelling | P1 |
| **Red Flag / Green Flag** | 2 | 3 min | 5 scenarios; rate | Values without an interview | P1 |
| **Most Likely To** | 2–8 | 3 min | Vote who fits the prompt | Group laughter | P2 |
| **Never Have I Ever** | 2–8 | 3 min | Tap if you have; optional story | Social, scalable | P2 |
| **Hot Takes** | 2–8 | 4 min | Agree/disagree on spicy-but-safe opinions | Debate, personality | P2 |
| **Finish the Sentence** | 2 | 2 min | Complete a prompt, compare | Creativity, vulnerability | P2 |
| **Guess My Vibe** | 2 | 2 min | Guess the partner's answers about themselves | Flirty, low stakes | P2 |
| **Love Language / Attachment Style** | 2 | 4 min | Fun quiz, compare results | Romance curiosity | P2 |
| **Story Spine** | 2 | 5 min | Build a story one line at a time | Co-creation, inside jokes | P2 |
| **Would You Press the Button?** | 2 | 2 min | Absurd trade-offs | Memorable, shareable | P2 |

**Design note:** conversation games should show both answers at the same time, then a short
"react" window. The fun is in the reaction, not the answer. Add a "steal the answer" or "bet on
your partner" variant for extra play.

### 3.2 Head-to-head games

| Game | Players | Time | Complexity | Why | Priority |
|---|---|---|---|---|---|
| **Connect 4** | 2 | 2–4 min | Low | Universal, quick, rematchable | P1 |
| **Draw & Guess** | 2 | 3–5 min | Medium | Creativity, laughter | P1 |
| **Memory Duel** | 2 | 2–3 min | Low | Focus, tension | P1 |
| **Tic-Tac-Toe (best of 5)** | 2 | 1 min | Trivial | Instant, tutorial game | P1 |
| **UNO (2-player)** | 2 | 5–8 min | Medium | Familiar, emotional | P2 |
| **Trivia Duel** | 2 | 4 min | Medium | Knowledge, categories | P2 |
| **Word Duel** | 2 | 3 min | Medium | Language, speed | P2 |
| **Emoji Charades** | 2 | 3 min | Low | Silly, expressive | P2 |
| **Air Hockey / Pool / Bowling** | 2 | 3–6 min | High | Skill, spectating | P2 |
| **Chess (blitz)** | 2 | 5–10 min | High | Niche, slow | P2 |

**Launch set:** Connect 4, Draw & Guess, Memory Duel, Tic-Tac-Toe, plus conversation games. These
cover quick, creative, competitive, and tutorial needs without a huge art budget.

### 3.3 Co-op games

| Game | Players | Time | Why |
|---|---|---|---|
| **Escape the Room** | 2 | 6–10 min | Teamwork, shared victory |
| **Puzzle Duo** | 2 | 4 min | Calm, cooperative |
| **Story Quest** | 2 | 8 min | Choices, role-play |
| **Draw Together** | 2 | 4 min | Silly, creative |
| **Music Guess** | 2 | 4 min | Shared taste |

Co-op is underrated: it removes the pressure of winning and gives two shy people a shared goal.

### 3.4 Party games (4–8)

| Game | Players | Time | Why |
|---|---|---|---|
| **Mafia / Werewolf** | 5–8 | 10 min | Social deduction, voice |
| **Spyfall** | 4–8 | 8 min | Questions, bluffing |
| **Codenames** | 4–8 | 10 min | Teamwork, language |
| **Trivia Night** | 4–8 | 10 min | Host-led, spectating |
| **Karaoke Roulette** | 2–8 | 5 min | Voice, laughter |
| **Truth or Dare: Group** | 4–8 | 8 min | High-risk; strict consent tiers |

Party games are Phase 3–4. They need voice or fast text, a host, and stronger moderation.

### 3.5 Couple games

| Game | Players | Time | Why |
|---|---|---|---|
| **How Well Do You Know Me?** | 2 | 5 min | Playful discovery |
| **Couple Trivia** | 2 | 5 min | Shared history |
| **Date Builder** | 2 | 5 min | Plans a fictional/real date |
| **Bucket List** | 2 | 5 min | Future talk |
| **Memory Lane** | 2 | 5 min | "Where did we meet?" |
| **Relationship Weather** | 2 | 3 min | Check-in, not a score |
| **Conflict Quest** | 2 | 8 min | Choose-your-own conflict resolution |
| **Co-op Escape** | 2 | 10 min | Teamwork |
| **Couple vs Couple** | 4 | 15 min | Game-night growth loop |

**Important:** couple features are for existing couples *and* connections that become couples.
They must not pressure friends into romance. Consent and relationship status are explicit.

---

## 4. Truth or Dare: the safety-critical game

Truth or Dare is the most requested and the most dangerous game. Design it like a fire drill.

### 4.1 Three decks

| Tier | Label | Content | Who can play |
|---|---|---|---|
| **Cozy** | "Soft" | favorite memory, compliment, silly talent, dream date | Everyone |
| **Flirty** | "Butterflies" | crush stories, love language, harmless flirt | Both opted into flirty |
| **After Dark** | "Midnight" | 18+ teasing, fantasies, boundaries | Both 18+ and explicitly opted in |

### 4.2 Hard rules

- No dare may ask for:
  - a photo, video, or voice note of a body;
  - a phone number, address, social handle, or exact location;
  - money, gift cards, crypto, or account credentials;
  - an act involving a third person without their consent;
  - anything illegal or involving minors.
- "Pass" is always available, one tap, no penalty.
- "End game" is always visible; it ends the game and returns to chat.
- Both players see the tier and can change it down at any time.
- The server validates every dare against a content policy; user-submitted dares are not allowed
  at launch.
- After the game: an aftercare screen with "How are you feeling?", "Take a break", "Report",
  "Block".
- A report during After Dark freezes the room and snapshots evidence.

### 4.3 Why not user-generated dares

User-generated spicy content is a moderation nightmare and a grooming vector. Start with a
curated deck written by the team and reviewed by a safety advisor. Add community submissions only
with pre-approval and a separate reputation system.

### 4.4 Flirty games that are not creepy

- **Would You Rather: Butterflies** — romantic dilemmas, no explicit content.
- **Red Flag Roulette** — spot the red flag in fictional scenarios; teaches boundaries.
- **Slow Burn** — one intimate question per day for 7 days; asynchronous, consent-based.
- **Love Letter** — write a short anonymous letter; the recipient can reply once.
- **Compliment Duel** — trade genuine compliments; vote for the most creative (positive only).
- **Kiss / Marry / Kill** — replace with **Date / Friend / Pass** to avoid violent framing.
- **Fantasy Draft** — build a fictional date from a budget; compare.

These are playful, shareable, and much safer than "sexy dare" generators.

---

## 5. Couple rooms (Duo Rooms)

### 5.1 What it is

A private, persistent room for two people — a couple, or two connections who want a shared space.
It is not a public chat room.

### 5.2 Features

| Feature | Detail |
|---|---|
| **Theme** | Strawberry, Midnight, Matcha, etc.; both can change |
| **Daily question** | One prompt per day; both answer; unlock a memory |
| **Memory jar** | Save messages, game results, and small moments |
| **Countdown** | Anniversary, next meetup, birthday (optional) |
| **Shared streak** | Days both checked in |
| **Relationship weather** | A 30-second check-in: sun / cloud / storm; no score |
| **Games** | Couple trivia, date builder, co-op escape |
| **Journal** | Private shared notes; either can delete |
| **Soundscape** | Rain, cafe, fire; optional |
| **Photo vault** | Optional, consent-first, auto-delete |

### 5.3 Couple Quest (30-day program)

A guided 30-day experience:

- Day 1: "How we met" memory.
- Day 7: "A thing I appreciate about you."
- Day 14: "A tiny adventure" (cook together, walk, playlist).
- Day 21: "A difficult question, kindly asked."
- Day 30: "Our highlight reel."

Each day unlocks a card, a question, or a mini-game. It is not a streak; missing a day does not
punish. It is a gentle structure for busy couples.

### 5.4 Couple vs Couple

- Four players, two couples, private room.
- Game show format: trivia about each other, charades, "who said it?", draw-off.
- Audience mode: up to 20 friends watch and react; no camera required.
- Seasonal tournament: bracket, leaderboard, cosmetic prizes.
- Safety: both members of each couple consent; no public discovery of couples; no ranking of
  relationship quality; no betting.

### 5.5 Monetization

- Couple plan: shared Pro, extra themes, memory jar, photo vault.
- Gift a theme or a date-night game pack.
- Event tickets for couple tournaments.
- Never sell "relationship scores" or "compatibility reports" as a paid truth.

---

## 6. Stories: interactive fiction

### 6.1 Why stories

Young people already love Episode, Choices, and interactive romance. A story is a low-pressure
way to spend 10 minutes, and a co-op story gives two people a shared experience without needing
to be witty in real time.

### 6.2 Formats

| Format | Length | Players | Example |
|---|---|---|---|
| **Micro-story** | 3–5 min | Solo | "The last train home" |
| **Episode** | 10–15 min | Solo | "Room 404" |
| **Co-op story** | 15–20 min | 2 | "The midnight diner" |
| **Couple story** | 20–30 min | 2 | "Our first trip" |
| **Seasonal** | 5–10 min | Solo/2 | Halloween, Valentine's, New Year |

### 6.3 Content genres

- Romance (cozy, slow burn, second chance)
- Dark romance (18+, warnings, fictional; no glorification of abuse)
- Mystery / thriller
- Comedy / chaos
- Campus life
- Fantasy / mythology
- Sci-fi / time loop
- Slice of life

### 6.4 Dark romance guardrails

"Dark romance" is a fiction genre, not a license for abuse. Rules:

- 18+ gate + content warning + explicit opt-in.
- Fictional characters only; no real-person scenarios.
- No instructions for stalking, coercion, or non-consensual acts.
- No sexual content involving minors (ever).
- A "this is fiction" interstitial and an aftercare card.
- A safety note: "If a relationship feels like this in real life, talk to someone. Resources."
- Writers' room reviews every episode against a content policy.
- No AI-generated explicit content; AI can assist with branching, not final writing.

### 6.5 Story engine

- JSON graph: nodes, choices, conditions, effects, content warnings.
- State stored in `story_progress` per profile; co-op state synced via the room.
- Choices can affect later scenes; no "game over" punishment; allow rewind to a checkpoint.
- Daily drops: one new episode per day for a series; push notification optional.
- Community voting: readers vote on the next branch; results announced in Echoes.
- Monetization: first 3 episodes free; Pro unlocks the season; no pay-per-choice.

---

## 7. Streaks that do not become a job

### 7.1 Streak types

| Type | What counts | Reset |
|---|---|---|
| **Daily streak** | Open the app + one meaningful action (chat, game, wall reply) | Miss a day |
| **Connection streak** | Both people interact in a connection that day | Miss a day |
| **Couple streak** | Both check in in the Duo Room | Miss a day |
| **Game streak** | Play one game | Miss a day |

### 7.2 Streak Garden

A small visual garden/pet that grows with the streak:

- Day 1: a seed.
- Day 3: a sprout.
- Day 7: a flower.
- Day 30: a tree with a creature.
- Miss a day: it wilts, not dies.
- A friend can "water" it once per month.
- Streak savers: 4 free / 8 Pro per month, auto-used.

### 7.3 Anti-dark-pattern rules

- No notification after 23:00 local unless the user chose a late window.
- No "you will lose everything!" copy. Use "Your garden misses you. One minute?"
- A visible "pause streak" button for exams, travel, or mental health.
- Streaks never affect matching, safety, or access to core features.
- If a user has not opened the app in 30 days, stop streak notifications entirely.

---

## 8. Seasonal events

| Event | Theme | Features |
|---|---|---|
| **Valentine's** | "Butterflies" | Flirty decks, couple rooms, love-letter wall |
| **Halloween** | "Midnight" | Dark romance stories, costume avatars, spooky games |
| **New Year** | "Fresh start" | Year-in-review, resolutions, time capsules |
| **Exam season** | "Study together" | Study rooms, pomodoro, vent wall, calm soundscapes |
| **Monsoon / summer** | Local | City-specific playlists, wall prompts, badges |
| **Pride** | "Be you" | Inclusive themes, community stories, safety resources |
| **Diwali / Eid / Christmas** | Local | Gift packs, greeting cards, family-safe themes |

Events are the cheapest content engine: a theme, a deck, a playlist, a badge, and a wall prompt.

---

## 9. Game economy

- **Coins** earned by playing, kind ratings, daily prompts, and events.
- **Spend on:** themes, frames, stickers, rematch tokens, gifts.
- **No loot boxes.** Direct purchase only.
- **No pay-to-win.** All games are fair and free.
- **Daily cap** on earned coins to prevent farming.
- **Transparency:** show the price and what you get; no dark patterns.
- **Gifting:** send a cosmetic to a friend; the recipient can decline.

---

## 10. Acceptance tests

- [ ] A game invite can be declined without ending the chat.
- [ ] A stale move returns `STALE_STATE` and does not change state.
- [ ] A client cannot claim a win; only the server decides.
- [ ] A player who disconnects for >30s can be replaced or the opponent can leave without penalty.
- [ ] A spectator cannot see hidden cards/answers.
- [ ] Truth or Dare rejects a dare that asks for a photo or contact info.
- [ ] "Pass" and "End game" are always available and always work.
- [ ] After Dark requires both users to opt in, every time.
- [ ] Aftercare screen appears after any After Dark game.
- [ ] A couple room is private and cannot be discovered publicly.
- [ ] A couple-vs-couple room requires all four players to consent.
- [ ] Story progress is saved and resumable.
- [ ] A dark romance story shows a content warning before the first scene.
- [ ] Streak notifications respect quiet hours and stop after 30 days of inactivity.
- [ ] A missed day wilts the garden but does not delete progress.
