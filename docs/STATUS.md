# Status — 2026-12-13

This is the repo-local “where am I / what is left” file. It is intentionally short.
The full plan lives in `../../blueprint/`. The cross-repo handoff is `../../HANDOFF.md`.

---

## Capability snapshot

| Area | State | Notes |
|---|---|---|
| 18+ gate + Terms/Privacy/Guidelines | ✅ | DB-driven versions, re-acceptance flow |
| Anonymous cookie session | ✅ | resume, rename, logout, IP rate limit |
| Realtime 1:1 chat | ✅ | WS envelope, ack, idempotent sends, typing |
| Matchmaking | ✅ | Redis FIFO, Postgres truth, cross-instance pub/sub |
| Matching compatibility | ✅ v1 | 12-candidate FIFO window; weighted interests/intent/mood + wait bonus; human summary |
| Presence + disconnect grace | ✅ | 25s match grace; 15s queue grace keeps a refresh in place |
| Report / block / evidence | ✅ | moderation repository, block-aware matching |
| Themes | ✅ | classic / christmas / midnight |
| Onboarding | ✅ | one-screen quick start: name, 18+, house rules; optional vibe/preferences |
| Conversation Deck (icebreakers) | ✅ v1 | 36 curated prompts, 3 tones, session-required API, composer icon |
| Quiet chat screen | ✅ | one header, one menu, one composer; safety drawer closed by default |
| Composer dock | ✅ | one-tap End, gamepad with live chat timer, one icebreaker line until the first message |
| Interests / vibe / intent | ✅ v1 | 16 curated interests, 5 intents, 5 moods; onboarding step; in match intro |
| Match preferences + Safe Lane | ✅ v1 | mutual gender filter, opt-in fallback, report/block-aware Safe Lane priority |
| Positive stamps + Spark | ✅ v1 | private would-again note, 2 curated stamps, mutual-only Spark with 7-day expiry |
| Retention | ✅ | daily in-process sweep + CLI/dry run; matches/messages 30 days, reports 180, ended sessions 30, Spark 7 days |
| Saved connections + streaks | ✅ v1 | private mutual keep, 3-link cap, online ring, UTC shared streak, report freeze/block sever |
| Connect 4 | ✅ v1 | server-authoritative board, invite/accept/decline/move/leave, reconnect, turn timer, match-bound |
| Tic Tac Toe | ✅ v1 | server-authoritative 9-cell board, host X / guest O, `game.cell`, turn timer, reconnect, match-bound |
| UNO | ✅ v1 | server-owned 108-card deck, 10s Basic/Stacking vote, private hands, +2/+4 stacking, 60s turns, reconnect, match-bound |
| Guess the Drawing | ✅ v1 | server-owned word deck, alternating artist/guesser, streamed vector strokes, live relay, speed scoring, 4-round recap, auto-erase |
| Truth or Dare | ✅ v2 | 5-second custom/curated vote, taker chooses truth/dare, alternating giver/taker prompts, in-panel Q&A, 72-card deck, auto-erase on end |
| Red Flag / Green Flag | ✅ v1 | 6 statements × 10 s, private simultaneous red/green call, hidden-answer presence, match % at the end, auto-erase |
| One Truth, Two Lies | ✅ v1 | 5 rounds, truth/lie/lie writing, server shuffle, hidden truth, one guess each, endless-score recap, auto-erase |
| Never Have I Ever | ✅ v1 | 8 curated prompts (3–10), cozy/playful/bold decks, private have/never answers, shared reveal, count recap, auto-erase |
| Moderation dashboard | ✅ v1 | internal Basic auth + CSRF, evidence snapshots, resolve/ban, audit trail, CLI fallback |
| Turnstile bot check | ✅ | optional locally, mandatory in production; public site key via `/v1/config` |
| Kill switches | ✅ | chat, matching, connections, games; safety actions never gated |
| Observability | ✅ | `/health/*`, `/status`, token-protected `/metrics`, JSON logs, optional Sentry |
| Backup / restore | ✅ | `ops/backup.ps1`, `ops/restore-drill.ps1`, verified drill |
| Two-browser E2E | ✅ | Playwright match/chat/Connect 4/Tic Tac Toe/Guess the Drawing/Truth or Dare v2/Red Flag Green Flag/One Truth Two Lies/Never Have I Ever/report/end; CI job configured |
| Load test | ✅ | documented local breaking point at 500–600 sockets |
| Daily retention | ✅ | in-process daily sweep + manual CLI/dry run |
| Campus/city launch seed | 📋 | operational checklist in `docs/RUNBOOK.md`; real invited people only |
| Echoes wall | ⬜ | text + human review first |
| Photos / voice / video | ⬜ | deferred; needs moderation + cost tier |
| Payments / Pro | ⬜ | deferred until retention proof |
| CI | ✅ | lint, unit, migration check, full integration, frontend build, Playwright E2E |
| mypy / frontend tests | ⬜ | after the next feature slice |
| Object storage / worker / push | ⬜ | not needed for launch slice |

---

## Done this session — Composer dock

**Goal:** take the reference screenshots' quick actions without adding another
toolbar row. The game, exit and first-line controls all live in the composer the
chat already has.

**What shipped:**

- A gamepad button sits beside the composer. Its small badge shows the same
  elapsed chat time as the header, and a green dot appears when a game is open.
  Tapping it opens the existing **Pick a game** sheet; the menu entry still works.
- A door button on the other side of the composer opens the existing **End this
  chat?** confirmation. Ending is still never a single accidental tap, and the
  menu item remains for people who look there first.
- One curated **Icebreaker** line sits above the composer while the match has no
  messages. Tapping it fills the composer and focuses the field; it never sends.
  The X dismisses it, a new match resets it, and the first message removes it for
  good. It uses the existing session-required deck endpoint.
- Nothing was added to the message area. Report and Block remain first in the one
  options menu; the safety drawer stays closed and one tap away.
- No backend, WebSocket, schema, dependency or protocol change.

**Verified:**

- `npm run build` passes; `ruff check app tests` passes.
- Playwright against the disposable API: `two-browser.spec.ts` **2 passed**,
  `doodle.spec.ts` **1 passed**, `uno.spec.ts` **1 passed**.
- Screenshots checked at 1440 px and 390 px: suggestion, gamepad timer badge,
  active-game dot, end button, and the unchanged one-header/one-menu layout.

---

## Done this session — Game library sheet

**Goal:** make all eight in-chat games discoverable in one scan without turning
the options menu into a list of eight commands. The reference screenshots showed
a categorised game picker; this takes the idea, not the dark theme.

**What shipped:**

- The chat menu now has one **Games** entry with an **In chat** chip when a
  game is open. It opens a **Pick a game** sheet instead of eight inline items.
- The sheet has **All / Talk / Play** filters, eight tinted icon tiles, a
  one-line description and a short tag per game, and a direct invite on tap.
  Truth or Dare and Never Have I Ever still route through their existing mood
  pickers before the invite leaves.
- If an invite or game is already open, the sheet leads with an **Already open**
  banner and one **Open X** button. The other cards are locked so a second game
  cannot be started by accident; the note keeps report/block in the chat menu.
- The chat header now groups presence into a small Online/Reconnecting chip and
  keeps the timer as quiet mono. No extra chrome, header rows or safety entry
  points were added.
- Safety is unchanged: Report and Block remain first in the same one-tap menu,
  the safety panel is still a closed drawer, and Escape/close return to the chat.
- Playwright helpers now open the shelf before choosing a game. No backend,
  WebSocket, schema, dependency or protocol change.

**Verified:**

- `npm run build` passes.
- Playwright against the disposable API: `two-browser.spec.ts` **2 passed**
  (46.7 s + 7.2 s), `doodle.spec.ts` **1 passed** (15.7 s), `uno.spec.ts`
  **1 passed** (23.8 s).
- Screenshots checked at 1440 px and 390 px: open shelf, Talk filter, active
  invite banner, and the compact header. The mobile sheet scrolls inside the
  modal; tabs, cards and close stay reachable.

---

## Done this session — Paper-and-ink visual refresh

**Goal:** make the app feel younger and warmer without adding noise, layouts or
features. Part one of the clarity pass: type and colour only.

**What shipped:**

- New display family: **Bricolage Grotesque Variable** replaces Fraunces. Chunky
  at headline sizes, upright, and no longer “classy serif”. Display weights sit at
  720–800; body copy stays 400–500 so small text reads light.
- Deeper paper-and-ink palette: `#f9f1df` paper, `#16130c` ink, `#f6c445` yellow,
  `#eb7a62` coral, `#a8dec1` mint, `#b5dcea` sky. Added `--label` (teal) and
  `--coral-ink` (text-safe coral) semantic tokens. Christmas and midnight
  palettes deepened to match.
- Labels: eyebrows moved from mono to DM Sans 600 uppercase teal; mono is now
  reserved for numbers, timers and receipts.
- `.serif-italic` renamed `.display-accent`; it is upright Bricolage 800 in
  coral, and dark ink inside `.hl` yellow highlights.
- Landing, onboarding, chat, legal and game-table display headings moved to the
  new family and weights; hard offset shadows use the ink token.
- `theme-color` and the theme-switcher swatches match the new paper values.
- `@fontsource/fraunces` removed, `@fontsource-variable/bricolage-grotesque`
  added.

**Verified:** `npm run build` passes; `ruff` clean (backend untouched); screenshots
checked in classic, Christmas and midnight at desktop and 390 px, plus onboarding,
legal, lobby and a real two-browser match. No extra dependencies, no schema/API/WS
change, and no layout or safety affordance moved.

---

## Done this session — UNO

**Goal:** a real two-player UNO table inside the chat, with private hands and no
new service, media pipeline or dependency.

**What shipped:**

- **Server-owned 108-card UNO.** `backend/app/games/uno.py` owns the deck, both
  hands, the draw pile, the discard, the active colour, the turn, pending
  stacks, the timeout counter and the scrubbed recap. Seven cards each. The
  client can only name one card from its own hand; it never sends a hand, a
  pile or a winner.
- **Ten-second Basic/Stacking vote.** The guest accepts, both people vote once,
  and matching votes win immediately. A split goes to whoever voted first, a
  lone vote wins at the deadline, and no votes fall back to Basic. Both choices
  are visible; the server locks the mode and deals.
- **Private hands.** `GameView.uno` is built per viewer. `game.uno.mode`,
  `game.uno.play`, `game.uno.draw` and `game.uno.pass` publish on each person's
  private `user_channel`; the shared room never carries either hand. The
  reconnect snapshot restores only that session's cards.
- **Rules.** Colour/value matching, Skip, Reverse, Wild and Wild Draw Four.
  Basic resolves draw cards instantly; Stacking builds `pending_draw` and lets
  the other person stack a legal +2/+4 or take the pile. An unplayable draw
  ends the turn; a playable one waits for play or keep-and-pass. The discard is
  reshuffled when the pile empties. Emptying a hand wins immediately.
- **Timeouts and scrubbing.** Each turn is 60 seconds. An expired turn
  auto-draws and passes, or takes a pending stack; four timeouts close the table
  with `reason:"timeout"` instead of sweeping forever. A client makes one safe
  `game.resolve` at the deadline and the maintenance sweep is the fallback.
  Completion erases both hands, the draw pile and the play history while
  keeping the counts and winner for the recap.
- **A quiet table.** One chat-menu entry and one compact strip carry the invite,
  turn clock, pending stack and result. The modal is one table: opponent backs,
  draw/discard piles, the hand, a colour chooser for wilds and a compact action
  bar. Report/block stay in the chat menu; `End game` is always reachable.
  `frontend/src/styles/uno.css` uses the existing tokens, stays legible in the
  midnight theme, and has responsive and laptop-height rules.
- **Events and settings.** `game.uno.mode`, `game.uno.play`, `game.uno.draw`
  and `game.uno.pass`; the shared invite/accept/decline/leave/state/result and
  `game.resolve` lifecycle is unchanged. Env: `UNO_MODE_VOTE_SECONDS=10`,
  `UNO_TURN_SECONDS=60`, `UNO_TIMEOUTS_BEFORE_ABANDON=4`. No migration:
  `games.state` already exists and `game_type` is VARCHAR(32).

**Verified locally (2026-12-12):**

- `ruff check app tests` clean.
- Pure rules: **17 passed** (`tests/test_uno_rules.py`) — deck composition,
  deal, private view, colour/symbol legality, wild choice, stacking, draw/pass,
  timeout and scrub.
- Two-session realtime: **6 passed** (`tests/test_uno_realtime.py`) — mode vote,
  private hands, draw decision, scrubbed win, expired stack and auto-draw,
  reconnect snapshot and leave/decline.
- Full backend suite: **296 passed** against real Postgres `5434` + Redis `6380`.
- `npm run build` passes.
- Playwright two-browser E2E: **4 passed (2.2 m)**, including a full UNO hand
  (invite, ten-second vote, legal plays and draws, a real win, both recaps and
  the play-again invite) alongside the existing chat, games and safety flows.

---

## Done this session — Guess the Drawing

**Goal:** a seventh in-chat game where one person draws a server-chosen word and
the other guesses it, live, without leaving the chat or adding a media pipeline.
Drawings are vector strokes streamed over the existing socket — nothing is
stored as an image and no new dependency is introduced.

**What shipped:**

- **Server-owned words and turns.** `backend/app/games/doodle.py` owns an
  84-word curated deck with aliases, the round rotation, hints, scoring, stroke
  validation and the untrusted-JSON parser. Four rounds by default (2–6); the
  host draws first and the pen alternates every round. The client never chooses
  or stores the word.
- **Secret word stays secret.** While a round is drawing, the shared
  `game.state` view has `word: null`; the artist gets a targeted
  `game.doodle.word` on their private `user_channel`, and only the artist's
  reconnect snapshot includes the word. After the reveal both people see it.
  The completed game scrubs words, guesses and strokes, keeping neutral round
  results and scores.
- **Vector strokes, not images.** The artist streams transient
  `game.doodle.live` chunks for the partner's preview, then commits one
  `game.doodle.stroke` with normalized 0–1000 points. Committed strokes are
  stored, ordered, capped (160 strokes / 600 points each / 8000 points total)
  and idempotent; live chunks are unacked and dropped after each stroke. Undo
  and clear are artist-only. The server validates the fixed colour/width/tool
  sets, so the wire contract cannot drift from the toolbar.
- **Guessing, skipping and timeouts.** The guesser gets 40-character guesses;
  correctness is server-side against the word plus aliases. 100 base points
  plus up to 50 speed points, with remaining time deciding the round. The
  artist can give up, either person can advance the reveal, and the 60-second
  drawing / 6-second reveal deadlines resolve safely so the chat never freezes.
  A forced-deadline `game.resolve` and the maintenance sweep are the fallback.
- **Reconnect and lifecycle.** The existing invite/accept/decline/leave flow,
  60-second invite expiry, match-end abandonment and `open_for_match` reconnect
  snapshot all carry the game. No migration: `games.state` already exists and
  `game_type` is already VARCHAR(32).
- **A spectacular but quiet UI.** One chat-menu entry opens a warm paper canvas
  with a dot grid, pen/eraser, seven inks, three widths, undo/clear/give up,
  a pinned secret-word card, hint letters, a live guess feed and a reveal
  banner. The final recap keeps the score and round-by-round history, erases the
  art and words, and offers `Play again`. One compact strip carries the active
  turn, clock and `Open canvas`, or the finished result. Report/block stay in
  the chat menu; `End game` is always reachable.
- **Events and env.** New `game.doodle.live`, `game.doodle.stroke`,
  `game.doodle.undo`, `game.doodle.clear`, `game.doodle.guess`,
  `game.doodle.skip`, `game.doodle.next` and `game.doodle.peek`, plus targeted
  `game.doodle.word`. `DOODLE_ROUNDS=4` (2–6),
  `DOODLE_DRAWING_SECONDS=60` (30–120), `DOODLE_REVEAL_SECONDS=6` (3–15),
  `DOODLE_STROKE_RATE_LIMIT=1800` and
  `DOODLE_STROKE_RATE_WINDOW_SECONDS=60`. The contract is documented first in
  `docs/PROTOCOL.md`.

**Verified locally (2026-12-12):**

- `ruff check app tests` clean.
- Pure rules: **27 passed** (`tests/test_doodle_rules.py`) — deck/privacy,
  rotation, stroke validation, guesses/aliases, speed scoring, timeouts, undo,
  clear, scrub and payload tampering.
- Two-session realtime: **2 passed** (`tests/test_doodle_realtime.py`) —
  invite/accept, targeted word only for the artist, live relay, committed
  stroke, guess/reveal, skip/next, reconnect word snapshot, timeout resolution
  and the scrubbed result.
- Full backend suite: **273 passed in 195 s** against real Postgres `5434` +
  Redis `6380`.
- `npm run build` passes.
- Playwright: **3 passed (1.3 m)**, including a full two-browser doodle game
  (invite, secret word, draw, guess, reveal, skip, four rounds, final recap,
  reopen from the strip, safety panel reachable again).

---

## Done this session — Tic Tac Toe

**Goal:** a sixth in-chat game where two people play a precise, hand-drawn Tic
Tac Toe board from their own side, without adding a second chat surface or a
ranked mode.

**What shipped:**

- **Server-authoritative nine squares.** `backend/app/games/tic_tac_toe.py` owns
  the empty board, cell validation, the eight winning lines, draw detection and
  the untrusted-JSON board parser. The host is X and moves first; the guest is
  O. A client can send only one square, never a board or a winner.
- **New `game.cell` event.** `{"game_id":"uuid","cell":0}` is strict-validated
  (0–8, no booleans) and registered in `PAYLOAD_MODELS` and `ACKED_EVENTS`.
  Connect 4 keeps `game.move` and its column contract unchanged. Accepted moves
  publish `game.state`; a win or draw also publishes `game.result` with
  `reason:"finished"`.
- **The existing lifecycle carries it.** Invite/accept/decline/leave, the
  60-second invite expiry, the 120-second `GAME_TURN_SECONDS` deadline, the
  maintenance sweep, match-end abandonment and reconnect snapshots all work for
  Tic Tac Toe. No migration: `games.board` already exists and `game_type` is a
  non-native VARCHAR(32).
- **A hand-drawn board.** The modal uses an accessible nine-button SVG board with
  a lightly inked squiggle grid, a two-stroke pencil X that draws on, a neat
  single-stroke O, an optimistic pending mark, a ghost preview on hover, a
  player/turn strip and a highlighter swipe across the winning line. Win/draw
  headlines, the turn clock and per-cell labels are announced; reduced-motion
  users get the finished marks immediately.
- **Quiet integration.** One chat-menu entry, one compact strip (turn to draw,
  `Open board`, `Leave`), and a finished strip (`View board`, `Play again`) keep
  the board one tap away without taking over the chat. Report/block stay in the
  chat menu; the game stays optional and unranked.

**Verified locally (2026-12-12):**

- `ruff check app tests` clean.
- Pure rules: **13 passed** (`tests/test_tic_tac_toe_rules.py`).
- Two-session realtime: **2 passed** (`tests/test_tic_tac_toe_realtime.py`) —
  invite/accept, host-first turns, wrong-turn and taken-cell rejection,
  reconnect board restore, win/result, a closed board, and a forced-deadline
  abandonment.
- Full backend suite: **244 passed** against real Postgres `5434` + Redis `6380`.
- `npm run build` passes.
- Playwright two-browser E2E: **2 passed (1.2 m)**, including a full Tic Tac
  Toe board from both sides, wrong-turn rejection, an X-line win, the winning
  cells/swipe and reopening the finished board from the compact strip.

---

## Done this session — Never Have I Ever

**Goal:** a fifth in-chat game where both people privately answer the same
curated prompt with “I have” or “Never have I”, then reveal together and talk
about it. No winner, no scoring, no pressure.

**What shipped:**

- **Curated decks, one shared prompt.** `backend/app/games/never_have_i_ever.py`
  owns three 18-prompt decks (cozy, playful, bold; 54 text-only prompts), the
  round shuffle, answer validation, timeout transitions and the scrub. Clients
  never send prompt text; `prompt_for_tone` only resolves a curated id. Eight
  prompts by default, configurable 3–10.
- **Private simultaneous answers.** Each prompt opens for 20 seconds. Both
  people answer `have` or `never`; the wire exposes only
  `answered_session_ids` while the prompt is open, so the partner sees “locked
  in”, never the choice. When both answers are stored the server opens a
  12-second reveal with both answers and one shared result:
  `both_have`, `one_has` or `both_never`.
- **Manual or timed advance.** Either person can send `game.nhie.next` once the
  reveal is open. A reveal timeout advances too. An answering timeout records
  `missed`, drops any lone answer without revealing it and moves on, so the game
  can never freeze the chat. Clients make one safe `game.resolve` call at the
  deadline; the maintenance sweep is the fallback.
- **Recap without a score.** Completion publishes only
  `both_have_rounds`, `one_has_rounds`, `both_never_rounds`, `missed_rounds` and
  a round-by-round result history. There is no winner and the view's `result`
  stays `null`.
- **Ephemeral by design.** Completion, leave, decline, invite expiry, an error
  or ending the conversation calls `scrub_state`, which keeps only tone, round,
  max rounds and the neutral history. Prompts, both answers and the stored seats
  are erased. The game is unranked and never changes rating or Spark.
- **Quiet UI.** One chat-menu entry opens a tone picker; the compact strip shows
  the current prompt, round and deadline and carries one route into the panel.
  The modal holds invite, the two answer buttons, a private “locked” state, the
  reveal and the count recap. Report/block stay in the chat menu and `End game`
  is always reachable.
- **Events and env.** New `game.nhie.answer` and `game.nhie.next`; the existing
  invite/accept/decline/leave/state/result lifecycle is unchanged.
  `NEVER_HAVE_I_EVER_ROUNDS=8` (3–10),
  `NEVER_HAVE_I_EVER_ANSWER_SECONDS=20` (10–60),
  `NEVER_HAVE_I_EVER_REVEAL_SECONDS=12` (5–30). The `tone` field is now
  required for both Truth or Dare and Never Have I Ever and rejected for the
  other games.
- **Migration.** `20261212_c8e0a2b4d6f8_never_have_i_ever_state.py` widens the
  non-native `games.game_type` VARCHAR from 16 to 32, because
  `never_have_i_ever` is 17 characters. Downgrade removes those rows before
  narrowing; no native enum has to be rebuilt.

**Verified locally (2026-12-12):**

- `ruff check app tests alembic` clean.
- Full backend suite: **229 passed in 176 s** against real Postgres `5434` +
  Redis `6380` (18 pure Never Have I Ever rules tests, 5 realtime tests).
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (41.9 s)**, now covering the tone
  picker, the private lock, three reveals (one yes, both yes, neither), the
  count recap, the erased recap strip and reopening the recap.

---

## Done this session — One Truth, Two Lies

**Goal:** a five-round in-chat game where both people write one truth and two
lies about the same topic, then get one guess at the partner's truth.

**What shipped:**

- **Five rounds, one shared topic per round.** `backend/app/games/two_lies.py`
  owns the curated non-sensitive topic deck (food, habits, small talents),
  the truth/lie/lie contract, shuffle, message validation, timeout transitions
  and the final scrub. The first box is the writer's truth; the other two are
  lies. The server shuffles the three before the partner sees them.
- **Simultaneous writing.** Both people get 90 seconds to fill three boxes.
  Empty, duplicate, overlong, newline, link, handle, email and phone inputs are
  rejected on the client and again on the server. Empty boxes cannot be
  submitted; the partner sees only `submitted_session_ids`, never the writer's
  text before both sets are in.
- **One hidden guess each.** When both sets are in, the server exposes both
  shuffled sets with `truth_id: null` and a 30-second guess window. Each person
  may guess once; repeating the same guess is idempotent, changing it is
  rejected. The partner sees only `guessed_session_ids` until both guesses are
  in. A timeout scores the guesses already stored; a missing guess is wrong.
- **Reveal and scoreline.** Both truth ids, both guesses and the per-round
  correctness history appear only at the reveal for 7 seconds, then the next
  topic deals automatically. One point per correct guess. Completion publishes
  the shared scoreline and round history.
- **Timeouts never freeze the chat.** A writing timeout records a missed round
  and drops partial text; a guessing timeout scores what is stored; a reveal
  timeout advances. Clients make one safe `game.resolve` call at the deadline
  and the maintenance sweep is the fallback.
- **Quiet UI.** One chat-menu entry, a compact phase-aware strip (write, guess,
  reveal, recap) and a modal that holds the topic, three labelled boxes, one
  guess, the reveal and the final score. Report/block stay in the chat menu;
  `End game` is always reachable.
- **Ephemeral by design.** Completion, leave, decline, invite expiry, an error
  or ending the conversation scrubs the topic, both sets, guesses and seats
  from `games.state`. Only the scoreline, round history and round count remain.
  The game is unranked and never changes rating or Spark eligibility.
- **Events and env.** New `game.write` and `game.guess`; the existing invite/
  accept/decline/leave/state/result lifecycle is unchanged. `TWO_LIES_ROUNDS=5`
  (3–7), `TWO_LIES_WRITE_SECONDS=90` (30–180), `TWO_LIES_GUESS_SECONDS=30`
  (10–60), `TWO_LIES_REVEAL_SECONDS=7` (3–15). No migration: `games.state` and
  the non-native `gametype` VARCHAR already exist.

**Verified locally (2026-12-12):**

- `ruff check app tests scripts` clean.
- Full backend suite: **206 passed in 160 s** against real Postgres `5434` +
  Redis `6380` (24 pure Two Lies rules tests, 5 realtime Two Lies tests).
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (51.7 s)**, now covering the invite,
  empty-box guard, hidden set, hidden guess presence, three rounds, the erased
  recap and the recap strip.

---

## Done this session — Red Flag / Green Flag

**Goal:** a fast, private compatibility game. Both people see the same
relationship statement for ten seconds, privately call it a red flag or a green
flag, and only learn how often they agreed at the end.

**What shipped:**

- **Six statements, ten seconds each.** The deck is server-owned and text-only.
  `backend/app/games/red_green_flag.py` owns the 5–7 statement setting, the
  curated deck, choice validation, timeout transitions and the scrub. Both
  answers advance the round immediately; there is no turn owner
  (`turn_session_id` stays `null`).
- **Choices are private until the reveal.** `game.flag` is validated and stored
  server-side. `RedGreenFlagView` exposes only `answered_session_ids`, so a
  client can never see the partner's choice. Running totals are redacted:
  `counted_rounds=0`, `matched_rounds=0`, `match_percentage=null`, `results=[]`
  while any statement is open. The partner only sees “locked in”.
- **Final recap.** Completion publishes the match percentage, matched/split/
  missed counts and a per-statement result line. A statement only counts when
  both people answered; a timeout records `missed` and a lone answer is not
  scored. Closed games scrub the statement text, choices and seats but keep the
  shared recap. Ending the conversation drops RGF state with Truth or Dare.
- **Quiet chat integration.** One chat-menu entry, a compact strip (statement,
  round, deadline, one route into the panel), and a modal for invite, voting and
  recap. Report and block stay in the chat menu; `End game` is always reachable.
- **Events and env.** `game.flag`; plus the existing invite/accept/decline/
  leave/state/resolve lifecycle. `RED_GREEN_FLAG_ROUNDS=6` (5–7) and
  `RED_GREEN_FLAG_ROUND_SECONDS=10`; no migration because `games.state` already
  exists.
- **Tests.** 16 pure rules tests plus 5 realtime tests (two sockets: privacy,
  both-answer advance, missed timeout, recap scrub, conversation-end scrub).

**Verified locally (2026-12-12):**

- `ruff check app tests` clean.
- Full backend suite: **177 passed in 167 s** against real Postgres `5434` +
  Redis `6380`.
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (21.9 s)**, including six RGF rounds,
  hidden partner choices, the 100% reveal, the recap strip and reopen.

---

## Done this session — Truth or Dare v2

**Goal:** turn the first in-chat game into a real giver/taker conversation:
the taker picks truth or dare, the giver sees that choice and supplies the
prompt, and the whole Q&A stays inside the panel until the game ends.

**What shipped:**

- **Five-second format vote.** After the guest accepts, both people choose
  `curated` (three dealt cards) or `custom` (the giver writes). Matching votes
  win immediately; a split is decided by the first voter; a lone vote wins at
  the deadline; no votes fall back to the curated deck. Clients make one safe
  `game.resolve` call at the deadline and the maintenance sweep is the fallback.
- **Giver/taker rounds.** The guest is the first taker, so the host gives the
  opening prompt after the guest picks truth or dare. The giver sees that choice
  and then picks a card or writes a 1–180 character prompt. The taker answers
  inside the panel (1–500 characters) or passes privately. Roles swap after
  every answer, pass or timeout; six rounds by default.
- **The panel stays open.** Removing the old “answer in chat” step also removed
  every automatic close. Closing the panel only hides it; `End game` is always
  in the footer and the compact strip always carries a route back in. Report
  and block remain in the chat menu.
- **Ephemeral transcript.** The running history powers the in-panel transcript
  and survives reconnect. Completion, leave, decline, invite expiry or ending
  the match scrubs prompts, answers and history from `games.state` before the
  result is published. Completed games keep counts only and never affect rating
  or Spark.
- **72-card curated deck.** Twelve truths and twelve dares per cozy/playful/bold
  tone, rewritten to be warmer, flirtier and more relationship-building. Every
  card is text-only and none asks for photos, links, contact details or leaving
  the app.
- **Events.** `game.vote`, `game.resolve`, `game.answer`; `game.done` removed.
  `game.draw` is taker-only during `choosing`; `game.choose` is giver-only during
  `giving`. `game.pass`, `game.nudge`, `game.leave` remain.
  `docs/PROTOCOL.md` is the contract.
- **Env.** Added `TRUTH_OR_DARE_MODE_VOTE_SECONDS=5` and
  `TRUTH_OR_DARE_ANSWER_MAX_CHARS=500`; existing round/choose/answer/custom/
  nudge knobs stay. No database migration: the change uses the existing
  `games.state` JSON shape.

**Verified locally (2026-12-12):**

- `ruff check app tests scripts` clean.
- Full backend suite: **156 passed in 129 s** against real Postgres `5434` +
  Redis `6380` (35 pure rules tests, 12 realtime Truth or Dare tests).
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (17.2 s)** covering mode vote, the
  guest's truth choice, curated cards for the host, in-panel answer, role swap,
  panel persistence, report and end.
- The E2E API uses a 15-second vote window; the 5-second default is proven by
  the rules and realtime tests.

---

## Done earlier — Truth or Dare v1

**Goal:** add a second in-chat game that keeps both people talking without
turning the chat into a panel.

**What shipped:**

- **Server-owned rounds.** `truth_or_dare` state on the existing `games` row;
  `app/games/truth_or_dare.py` owns the curated decks, mode switching, prompt
  validation and turn transitions. Phases are `choosing → picking → answering →
  next round`; six rounds by default; the guest chooses first.
- **Events.** `game.invite` accepts `tone`; new `game.draw`, `game.choose`,
  `game.done`, `game.pass`, `game.nudge`, and a partner-only `game.nudged`.
  `docs/PROTOCOL.md` is the contract. One open game per match still holds.
- **Safety by design.** Deck prompts are curated per tone and never ask for
  photos, links, contact details, or leaving the chat. Custom prompts are
  1–180 characters and reject links/handles/contact details. Passing is private
  and penalty-free; an expired round is auto-passed by the maintenance sweep so
  a game can never freeze the chat.
- **Quiet UI.** The menu offers `Play Truth or Dare`; the launcher picks a tone
  (cozy/playful/bold), then the compact game strip handles invite/accept,
  prompts, Done/Pass, and nudges. The full panel is only opened on purpose;
  when a prompt lands the panel closes so the answer happens in the composer.
  A recap opens once at completion, and a compact completed strip keeps it
  reachable after the panel closes.
- **Reconnect + shared timer.** The shared `GameClock` replaces Connect 4's
  local clock and both games use the server deadline. Reconnect restores the
  current round, dealt options, prompt and history.
- **Env.** `TRUTH_OR_DARE_ROUNDS`, `TRUTH_OR_DARE_CHOOSE_SECONDS`,
  `TRUTH_OR_DARE_ANSWER_SECONDS`, `TRUTH_OR_DARE_CUSTOM_MAX_CHARS`,
  `TRUTH_OR_DARE_NUDGE_COOLDOWN_SECONDS`; the maintenance interval drives the
  timeout sweep.
- **Migration.** `20261212_b7d9f1c3e5a2_truth_or_dare_state.py` adds the
  nullable `games.state` payload; Connect 4 keeps using `games.board`.

**Verified locally (2026-12-11):**

- `ruff check app tests` clean.
- Full backend suite: **130 passed in 138 s** against real Postgres `5434` +
  Redis `6380`.
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (1.2 m)**, now covering Connect 4 and a
  complete Truth or Dare round (invite → tone → draw → pick → answer in chat →
  done → next chooser) plus report/end.

---

## Done this session — Phase A launch slice

**Goal:** finish the half-built launch slice and make it operable: one in-chat
game, a real moderation workflow, bot protection, kill switches, production
hardening, observability, backups, retention, and honest end-to-end verification.

**What shipped:**

- **Connect 4 v1.** New `games` table and `app/games/connect4.py` rules. The
  server owns the board, turn order, win/draw detection and the 120-second turn
  timer; the client only sends a column. `game.invite`, `game.accept`,
  `game.decline`, `game.move`, `game.leave`; an invite expires after 60 seconds,
  a reconnect restores the open board, and ending the match abandons it. An
  expired board no longer blocks a fresh invite while the sweeper is between
  ticks. Unranked, no Spark/connection effect. Feature flag `FEATURE_GAMES_ENABLED`.
- **Moderation dashboard v1.** `/internal/moderation` is a server-rendered
  operator surface, absent from OpenAPI, protected by HTTP Basic
  (`MODERATION_ADMIN_TOKEN`) plus double-submit CSRF. It shows the report queue
  and evidence snapshot, records reviewed/dismissed decisions and optional bans
  in `moderation_actions`, and ends a banned session's active match. The
  `scripts.moderation` CLI remains the fallback. No report text is rendered with
  `innerHTML`.
- **Turnstile.** Session creation accepts a Turnstile token; the server verifies
  it with Cloudflare and fails closed when enabled. The site key is exposed only
  through `/v1/config`. Locally optional, mandatory in production.
- **Kill switches.** `FEATURE_CHAT_ENABLED`, `FEATURE_MATCHING_ENABLED`,
  `FEATURE_CONNECTIONS_ENABLED`, `FEATURE_GAMES_ENABLED` are enforced in services
  and reflected in `/v1/config` so the SPA hides an action it knows will fail.
  End/report/block stay available when a surface is paused.
- **Deploy hardening.** Production startup now fails closed on an insecure
  cookie, non-HTTPS base URL, localhost origin, disabled/missing Turnstile, or an
  empty moderation token. Docker image runs as non-root, runs migrations and the
  idempotent legal seed, and has a liveness health check. Compose is documented
  as the production template; `.env.example` stays local-first.
- **Observability.** Dependency-free Prometheus text registry at `/metrics`
  (Bearer token when `METRICS_TOKEN` is set), `/status` for status pages,
  `/health/live` and `/health/ready`, request IDs, JSON logs, and an optional
  lazy Sentry hook. No new required dependency.
- **Backups and restore.** `ops/backup.ps1` writes a verified custom-format dump
  and keeps a rolling window; `ops/restore-drill.ps1` restores into a scratch
  database and checks migrations, policies and row counts. Both are documented
  in `docs/RUNBOOK.md`.
- **Playwright two-browser E2E.** Two isolated browser contexts match, chat,
  play Connect 4, report and end against a disposable real API. CI is configured
  to run the same test on Ubuntu Chromium.
- **Load test.** `scripts/load_ws.py` drives real sessions/sockets through one
  local API. Measured: 200 pairs/400 sockets and 250 pairs/500 sockets passed;
  300 pairs/600 sockets failed with setup `ConnectTimeout` at 560/600 connected;
  400 pairs/800 sockets failed with 658/800 connected. The local breaking point
  is between 250 and 300 pairs (500–600 sockets) on the 8 GB Windows laptop; this
  is not a production capacity promise. Method and numbers are in the runbook.
- **Daily retention.** The API runs retention once per UTC day after
  `RETENTION_SWEEP_HOUR_UTC` with a Redis claim, and `scripts.retention`
  supports a manual run and a transactional `--dry-run`. Windows: 30-day
  matches/messages, 180-day reports, 30-day ended sessions, 7-day Sparks.
- **Legal version bump.** Terms, Privacy and Guidelines are now `1.1.0` and the
  seed is idempotent (`--if-missing`), so a deploy cannot silently replace a
  newer policy.
- **Campus/city seed.** Documented as an operational checklist in
  `docs/RUNBOOK.md`: one city and 2–3 campuses, 50+ real invited people, no fake
  users or synthetic supply, then measure match rate/wait/report rate before
  expanding.

**Verified locally (2026-12-11):**

- `ruff check app tests` clean.
- **109 backend tests passed** against real Postgres `5434` + Redis `6380`.
- `npm run build` passes.
- Playwright two-browser E2E: **1 passed (31.9 s)**.
- `alembic upgrade head` and `alembic check`: no new upgrade operations. A
  known SQLAlchemy warning about the deliberate `matches`/`saved_connections`
  cycle remains; it does not produce a migration diff.
- Backup then restore drill passed: dump written, restored to
  `chatter2_restore_drill`, verified 18 sessions, 14 matches, 27 messages,
  1 report and 4 current policies.
- No hosted production deploy was performed; the production guard and Compose
  template were reviewed locally. Record that distinction before claiming a
  launch.

**Operational docs:** `docs/RUNBOOK.md` covers production settings, reverse
proxy/TLS, health and metrics, moderation access, Sentry, retention, backup and
restore, the E2E/load-test method, the breaking point, and the campus/city seed.
`docs/START.md` is the quick startup card; `docs/LOCAL_GUIDE.md` is the full
local walkthrough (two-browser test, moderation login, automated checks, reset
and stop steps).

---

## Done this session — Saved connections + shared streak

**Problem:** a mutual Spark said “you both would talk again” but there was no safe
next step. Reconnecting was deliberately closed, so the reveal was a dead end.

**What shipped:**

- A Spark is now an offer. Each person can keep it privately; the other person is not
  told until both keep it. Pending keeps count toward the caller's 3-connection limit
  and can be withdrawn silently, returning the Spark to open until it fades.
- `saved_connections` stores the pair in UUID order, the two private keep timestamps,
  activation/freeze/expiry, and the shared streak. Migration
  `20261211_e7b2c4d6f8a1_saved_connections.py`; `matches.connection_id` marks rooms
  opened from a connection.
- Two keeps activate one connection and publish `connection.ready` to both user
  channels. Ringing (`POST /v1/connections/{id}/ring`) requires both people online and
  free, opens a normal private room, and sends `connection.matched` with
  `context.connection: true`. A busy partner is never pulled out of a chat.
- Connection rooms are normal matches for safety and retention, but the post-chat
  rating is suppressed (`rating_reason: connection_chat`) because keeping already
  answered the Spark.
- The shared streak counts a UTC day only when both people sent at least one message
  in a connection room. A missed day resets it; it never affects matching or access.
- Safety: a report freezes the connection, a block deletes it, and removing an active
  connection is silent and final for that pair. The reported partner now sees neutral
  ending copy and never the reporter's receipt. Report/block stay one tap away.
- Frontend: a compact connections shelf in the lobby with presence, streak, Ring /
  Away, and silent remove; a keep action in the Spark reveal and lobby shelf; a
  withdraw confirm; connection-chat closing copy; quiet 30-second presence refresh
  while the lobby shows connections. The active chat is still one header, one options
  menu, one composer.
- Connections are session-bound. The UI states that signing out removes them. No
  offline inbox, no push, no new dependency, and no paid service.
- Env knobs: `CONNECTION_LIMIT` (3), `CONNECTION_RING_RATE_LIMIT` (10),
  `CONNECTION_RING_RATE_WINDOW_SECONDS` (60).

**Verified (2026-12-11):** `ruff check app tests` clean; **70 backend tests passed**
against real Postgres `5434` + Redis `6380`; `npm run build` passes. `docs/PROTOCOL.md`
documents the keep/ring/streak contract and the new events.

---

## Done this session — Spark clarity

**Problem:** a mutual Spark revealed “you both said yes” but gave no next step,
and the lobby shelf could read like a pending connection. Reconnecting does not
exist yet, so the UI must not imply it.

**What shipped:**

- The reveal now says only the two people see it, reconnecting is not open yet,
  there is nothing to manage, and it fades after seven days. The existing action
  buttons still offer “Meet someone new” or “Done for now.”
- The lobby shelf says “you both said yes” and shows the real time left
  (“Private · fades in 6 days”) instead of a static “7 days.”
- No backend, schema, WebSocket, or rating-semantics changes.
- Verified: `npm run build` passes. `ruff check app tests` remains clean; the
  latest full backend suite is **59 passed**.

---

## Done this session — Queue refresh resilience

**Problem:** refreshing the page while searching dropped the browser back to the
lobby, even though the server still had the session in the queue. The old
disconnect cleanup also removed the queue entry immediately, so a refresh could
silently lose the place.

**What shipped:**

- A reconnect now receives `queue.joined` after `hello.ack` when the session is
  still waiting, so the client returns to the searching screen with the original
  position and queue time.
- Calling `queue.join` again keeps the existing queue score instead of moving the
  waiter to the back.
- Disconnecting starts a **15-second queue grace** (`QUEUE_DISCONNECT_GRACE_SECONDS`)
  instead of removing the entry at once. A fast refresh keeps the place; a closed
  tab is removed after the window, so it cannot be matched.
- `docs/PROTOCOL.md` documents the reconnect behavior and the grace window.
- New integration coverage: queue place restored across reconnect, repeat
  `queue.join` keeps the original time, `queue.leave` is final, and the entry
  expires after the grace window.
- Verified: `ruff check app tests` clean; **59 backend tests passed** against real
  Postgres + Redis; `npm run build` passes.

---

## Done this session — First-minute polish

**Problem:** the first seconds after a match should feel ready, not like another
screen to operate. The composer was not focused, the empty state offered a second
icebreaker entry, and some copy promised more than the system does.

**What shipped:**

- The composer focuses when a match opens on a fine-pointer device; touch devices
  keep the keyboard closed. A prefilled opener keeps the caret at the end.
- Removed the empty-state “Need a first line?” button. The composer’s deck icon is
  now the single icebreaker entry, available before and after the first message.
- Copy tightened: “one screen” instead of “one tap,” no “random pairing” claim,
  no fixed “20 seconds” promise, and no “nothing is saved” line. The search screen
  now says no chat exists until a match.
- No backend, schema, or WebSocket changes.
- Verified: `npm run build` passes; `ruff check app tests` clean; **57 backend
  tests passed** against real Postgres + Redis.

---

## Done this session — End-of-chat flow

**Problem:** the optional rating card sat between the user and the next actions.
Leaving should be immediate; the private note should be available without
becoming the exit.

**What shipped:**

- “Meet someone new” and “Done for now” now appear directly under the ending copy
  (and any Spark reveal), before the optional rating.
- The rating is compact: the verdict choices are visible first; stamps and “Send
  privately” appear only after a verdict is chosen. “Not now” dismisses it.
- No rating semantics changed: private note, mutual-only Spark, no rejection
  notification, no backend, schema, or WebSocket changes.
- Verified: `npm run build` passes; `ruff check app tests` clean; **57 backend
  tests passed** against real Postgres + Redis.

---

## Done this session — Quick-start entry + stranger-only clarity

**Problem:** the first-time path had four steps and a wall of copy. The product is
one anonymous conversation; the entry should feel like one too.

**What shipped:**

- `/chat` onboarding is now one screen: a prefilled name with a reroll button, an
  18+ confirmation, one house-rules acceptance (Terms, Privacy and Guidelines open
  in place), and “Start chatting”. No progress bar, no name-suggestion chips, and
  no forced vibe or preference step.
- Vibe, intent, mood and match preferences are optional behind one disclosure. They
  write to the same validated server fields as before.
- The primary CTA now auto-queues. `/chat?start=1` is consumed once, removed from
  the URL, and used by the landing, header, footer, legal and 404 links. A new
  session goes straight to “finding someone” instead of stopping at the lobby.
- Landing opener cards keep their `prompt` through first-time onboarding, so the
  line the visitor picked is waiting in the composer after the match.
- The landing hero has one clear action, and the scrolling marquee was removed.
- Stranger-only stays: no inbox, follow, connections, searchable history or public
  profile. The lobby still offers only “Meet a stranger”.
- Storage note: a rating does not store message text. It stores the anonymous
  session IDs, verdict, and zero to two curated stamps; the display name remains on
  the session. `backend/scripts/retention.py` deletes ended matches and their
  messages after 30 days, reports after 180, and Sparks expire after 7 days. Keep
  that retention command scheduled daily in production.

**Verified (2026-12-11):** `ruff check app tests` clean; **57 backend tests passed**
against real Postgres + Redis; `npm run build` passes.

---

## Done this session — Positive stamps + Spark v1

**Problem:** after a chat closes there was no safe way to say “that was good”.
Anything public becomes a score or a rejection, and anything one-sided becomes pressure.

**What shipped:**

- One private post-chat note per person: verdict `would` / `unsure` / `no` and zero
  to two stamps from ten curated positive slugs. No free text, stars, percentages,
  or public negatives.
- Eligibility is server-owned: ended match, at least 3 minutes, each person sent at
  least 5 messages, no report or block, session at least 1 hour old or 3 completed
  chats, and at most 20 notes per UTC day. A retry returns the stored note instead of
  writing another.
- WebSocket contract: `vibe.rate`; `vibe.rated` confirms only the writer's own note;
  `spark.created` is sent to both people only when both said `would`. A one-sided yes
  produces no event, notification, or reveal. Spark rows expire after 7 days.
  `chat.ended` now carries `match_id`, `rating_eligible`, and `rating_reason`.
- `/v1/sessions/me` returns the session's own received stamps (max 3, ranked by a
  90-day half-life over 180 days), `stamp_count`, and the latest active `spark`.
  Stamps are aggregates; a partner's individual verdict and tag choices are never sent.
- Frontend: optional dismissible card in the ended panel, private “note sent” receipt,
  quiet Spark reveal, and a small private stamps/Spark shelf on the lobby. The active
  chat remains one header, one options menu, one composer.
- Migration `20261211_d4f6a8b0c2e5_vibe_ratings_spark.py`; env knobs in
  `.env.example` (`VIBE_RATING_*`, `VIBE_STAMP_*`, `SPARK_TTL_DAYS`).
- Tests: 10 pure eligibility/stamp tests + 3 realtime tests covering mutual Spark,
  one-sided silence, idempotent retry, report ineligibility, and `/me` reads.

**Verified (2026-12-11):** `ruff check app tests` clean; **57 backend tests passed**
against real Postgres + Redis; `npm run build` passes.

---

## Done this session — Match preferences + Safe Lane v1

**Problem:** the queue only understood “everyone”, and a report protected the
reporter but not the next person. Women had no way to say who they wanted to meet.

**What shipped:**

- Private session fields: `gender`, `looking_for` (canonical CSV),
  `open_to_fallback` (default on), `safe_lane` (default off). Gender is never
  included in a partner payload and is not searchable.
- Onboarding gains an optional “Who would you like to meet?” step, and the
  session rail gains a compact editor so Safe Lane is always reversible.
- `PATCH /v1/sessions/me/preferences` replaces the full preference set. Safe Lane
  is offered to women and non-binary people only and is rejected server-side for
  anyone else, even if a client sends the flag directly.
- Matching is a **mutual** filter: both sides' `looking_for` must accept the
  other. Fallback only relaxes the side that has waited past
  `PREFERENCE_FALLBACK_SECONDS`; it never overrides the other person's choice.
- Safe Lane adds a private queue head start (`SAFE_LANE_PRIORITY_SECONDS`) and
  skips candidates with an open report in the window or blocks from
  `SAFE_LANE_BLOCK_THRESHOLD` distinct women/non-binary users. It applies no matter
  which side triggered the scan. The head start is removed when computing real
  wait time, so enabling Safe Lane does not widen someone's preference instantly.
- People who fail only a soft preference/Safe Lane filter keep their original
  queue position; only inactive, offline, blocked, or already-matched sessions
  are dropped from the scan window.
- Migration `20261211_c2d4e6f8a9b1_match_preferences.py`; new env knobs in
  `.env.example`. No new dependency or paid service.
- Tests: 8 preference unit tests, 6 HTTP contract tests (defaults, storage,
  update, Safe Lane rejection, unknown gender, catalog), and 2 realtime tests
  (mutual exclusion, report-aware Safe Lane). Full backend suite **44 passed**
  against real Postgres
  + Redis; `ruff` clean; `npm run build` passes.

---

## Done this session — Matching compatibility v1

**Problem:** strict FIFO paired whoever clicked at the same second, ignoring the
curated vibe they had just chosen.

**What shipped:**

- `app/services/compatibility_service.py`: deterministic score from shared
  interests (2 each, max 4), same intent (2), same mood (1), and a capped wait
  bonus (up to 1 over 10 minutes). No gender, location, or popularity signals.
- Matchmaking now pops a short 12-candidate FIFO window, hard-filters each one
  through the existing safety checks, scores the survivors, and claims the best.
  Non-selected candidates are returned to their original queue positions.
- The match stores `compatibility_score` (debug only) and `match_summary` (one
  human sentence). `queue.matched`, `match.resumed`, and
  `hello.ack.active_match` gain an optional `context.summary`.
- Frontend shows the sentence as a single quiet line in the empty state, never a
  percentage.
- Tests: 6 pure scorer tests + a realtime test proving the summary is identical
  for both sides and survives resume.
- Migration: `20261211_8b1f0c2d4e6a_match_compatibility.py`.

**Verified (2026-12-11):** `ruff` clean, full backend suite **28 passed** against
real Postgres + Redis, `npm run build` passes.

---

## Done this session — Vibe onboarding v1

**Problem:** two strangers with no shared context spend the first minute on
“hey / hi / asl”. A small, curated vibe gives them a real first line without
creating a public profile.

**What shipped:**

- Backend `GET /v1/vibes` (public catalog, `no-store`) and optional vibe fields on
  `POST /v1/sessions`: 3–5 interests, one intent, one mood.
- Curated taxonomy only: 16 interest slugs, 5 intents, 5 moods, labels resolved on
  the server. No free text, no moderation surface, no extra table for intent/mood.
- `session_interests` table (`session_id`, `slug`, `position`) + Alembic migration;
  interests are deleted with the session.
- `GET /v1/sessions/me` returns the session’s own vibe; every `partner` object in
  `queue.matched`, `match.resumed`, and `hello.ack.active_match` carries the
  partner’s display-ready vibe. It is never searchable or public.
- Frontend onboarding now has a real “Your vibe” step with chips, a 3–5 counter,
  intent/mood pickers, and “Skip for now”. The chat empty state stays one line plus
  one “Need a first line?” button.
- Tests: 4 unit tests for the taxonomy/view mapping + 3 HTTP tests for the catalog,
  storage, and validation; a realtime test proves the vibe survives resume.

**Verified:** `ruff check app tests` clean; vibe + icebreaker unit tests pass.
Full integration suite needs Docker; run it before shipping the next slice.

---

## Done this session — Conversation Deck v1

**Problem:** the first two minutes with a stranger are the hardest; the existing empty-state
prompts disappear after the first message.

**What shipped:**

- Backend `GET /v1/icebreakers` with `tone` (`cozy|playful|deep`) and `limit` (1–12).
- 36 curated prompts; stable per session per UTC day; no database writes.
- `app/services/icebreaker_service.py`, `app/api/routes/icebreakers.py`,
  schemas `IcebreakerPrompt` / `IcebreakerDeck`.
- Frontend `IcebreakerDeck` modal: tone tabs, skeleton, retry, focus-trapped modal;
  one sparkles icon in the composer and a single empty-state link.
- Prompt selection fills the composer; it never sends automatically (consent/control).
- Tests: 4 unit tests, 1 HTTP contract test (auth, stability, validation).

## Done this session — quiet chat screen

- Removed the duplicate top bar during chat, “Stranger” tag, separate End button, timestamps,
  keyboard hints, and the large four-prompt intro card.
- Chat is now one header, one options menu, one composer; safety opens as a drawer.
- Empty state is one line plus one “Need a first line?” button; typing is three dots.
- Report/block stay one tap away; the safety panel and all its content are unchanged.

**Verified (2026-12-11):** `ruff check app tests` clean; `npm run build` passes; the **full
backend suite passes (13 tests)** against real Postgres and Redis, including the new HTTP test.

---

## Next (in order)

1. Run the campus/city launch seed and watch match rate, wait, report rate and
   retention for one cohort. Do not backfill with fake users.
2. Echoes wall (text, human review) — the next product feature.
3. Theme Studio + PWA/push.

Do **not** start Pro, photos, voice notes, cosmetics, payments, age assurance,
or the privacy center until retention and moderation are proven with real
cohort data.

---

## Invariants

- 18+ only, always.
- Mutual consent for preferences, flirty content, photos, connections.
- A pending keep is private and withdrawable; a connection needs two keeps.
- No fake users/bots, no public star ratings, no exact location, no ads in chat.
- Cheap tier first; heavy features wait for revenue.
- Never claim a feature is verified when the test could not run.
