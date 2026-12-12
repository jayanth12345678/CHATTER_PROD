# Chatter realtime protocol — v1.0

> **This document is the source of truth.** Change it before changing
> `backend/app/realtime/envelope.py`. The server and browser client are both
> written against this contract.

## 1. Transport and identity

| Item | Value |
|---|---|
| Endpoint (local) | `ws://localhost:8002/ws` |
| Endpoint (production) | `wss://<host>/ws` through the reverse proxy |
| Identity | `HttpOnly` cookie `chatter_session`, set by `POST /v1/sessions` |
| Token in URL | Never. A socket is authenticated by the cookie only. |
| Sockets per session | One. A newer socket replaces the old one (close `4005`). |
| Origin | Browser `Origin` must be in `WS_ALLOWED_ORIGINS` (CSWSH protection). Non-browser clients may omit it. |
| Frame size | 16 KiB maximum (`--ws-max-size 16384`), enforced again in the app. |
| Idle timeout | The client sends `ping` every 20 s. No frame for 65 s closes the socket with `4001`. |
| Reconnect | The browser retries with jittered exponential backoff. The session cookie survives, so the match can be resumed. |

The socket is stateful but the **match is durable in PostgreSQL**. A reconnect
receives the active match and its recent messages again; nothing is lost because
one browser tab went to sleep.

## 2. Envelope

Every frame, in both directions:

```json
{ "type": "chat.message", "seq": 42, "payload": { "body": "hey" } }
```

| Field | Rules |
|---|---|
| `type` | One of the names in this document. Unknown types get `error/UNKNOWN_EVENT`. |
| `seq` | Client counter or server counter, starting at 1. Never compare the two. |
| `payload` | Always an object. Extra unknown keys are ignored by clients; required keys are validated by the server. |

Rules:

1. Request/response events are acknowledged with
   `{"type":"ack","seq":<client seq>,"payload":{"for":"<event>","accepted":true}}`.
   An ack is the one frame whose envelope `seq` echoes the **client's** seq, so
   the browser can match it to the request without a second id field.
2. All other server events use a separate monotonic counter per connection.
3. `client_msg_id` (UUID v4, generated in the browser) is the idempotency key for
   `chat.message`. A retried message is stored once and broadcast once.
4. Invalid frames never crash the loop. The server sends `error` and keeps the
   socket open, up to 10 malformed frames, then closes `4006`.
5. A new connection must send `hello` within 15 s. Any other first frame closes
   `4006`.

## 3. Client → server events

| Event | Payload | Ack | Notes |
|---|---|---|---|
| `hello` | `{"client_version":"1.0"}` | no | Must be first. Server replies `hello.ack`. |
| `ping` | `{}` | no | Every 20 s; refreshes presence. Server replies `pong`. |
| `queue.join` | `{}` | yes | Joins the global 18+ pool. Ends nothing implicitly. |
| `queue.leave` | `{}` | yes | Leaves the queue if waiting. |
| `chat.message` | `{"client_msg_id":"uuid", "body":"text"}` | yes | `body` 1–800 characters after trimming. Plain text only. |
| `chat.typing` | `{"is_typing":true}` | no | Client throttles to one frame per 2 s. Ephemeral. |
| `chat.end` | `{"reason":"leave"\|"skip"}` | yes | Ends the match for both people; the socket stays open. |
| `chat.report` | `{"category":"...", "note":"...", "block":true\|false}` | yes | Ends the match, saves a moderation report, optionally blocks. |
| `chat.block` | `{}` | yes | Ends the match and blocks the partner from future pairing. |
| `vibe.rate` | `{"match_id":"uuid", "verdict":"would"\|"unsure"\|"no", "tags":["funny","kind"]}` | yes | Post-chat note. `tags` is optional, 0–2 curated slugs. Idempotent per match. |
| `game.invite` | `{"game":"connect4"\|"tic_tac_toe"\|"uno"\|"truth_or_dare"\|"red_green_flag"\|"two_lies"\|"never_have_i_ever", "tone":"cozy"\|"playful"\|"bold"}` | yes | Offers a game inside the active chat. One open invite/game per match. `tone` is required for Truth or Dare and Never Have I Ever and must be absent for Connect 4, Tic Tac Toe, UNO, Red Flag / Green Flag and One Truth, Two Lies. |
| `game.accept` | `{"game_id":"uuid"}` | yes | Only the invited guest; starts the game. Connect 4 and Tic Tac Toe give the host the first move. UNO starts a 10-second classic/stacking mode vote. Truth or Dare starts a 5-second format vote. Red Flag / Green Flag opens its first 10-second statement. One Truth, Two Lies opens the first writing round. Never Have I Ever deals its first prompt. |
| `game.decline` | `{"game_id":"uuid"}` | yes | Only the invited guest; closes the invite without touching the chat. |
| `game.move` | `{"game_id":"uuid", "column":0}` | yes | Connect 4 only. Column 0–6. The server owns the board, turn order and win detection. |
| `game.cell` | `{"game_id":"uuid", "cell":0}` | yes | Tic Tac Toe only. Cell 0–8 in reading order. The server owns the board, turn order and win detection. |
| `game.vote` | `{"game_id":"uuid", "format":"custom"\|"curated"}` | yes | Truth or Dare only, during `mode_vote`. Each person votes once and cannot change it. Both the same wins; different votes are decided by whoever voted first. A lone vote wins at the deadline; no votes means `curated`. |
| `game.flag` | `{"game_id":"uuid", "choice":"red"\|"green"}` | yes | Red Flag / Green Flag only, during `voting`. Each person locks one private choice per statement. Repeating the same choice is idempotent; changing it is rejected. The choice is never echoed to the partner. When both are in, the server advances immediately. |
| `game.write` | `{"game_id":"uuid", "statements":["truth","lie","lie"]}` | yes | One Truth, Two Lies only, during `writing`. Exactly three text statements, each 2–90 characters after trimming. The first entry is the writer's truth and the other two are lies; the server shuffles the display order before the partner sees them. Empty, duplicate, link/handle/contact text is rejected. One submission per round, no edits. |
| `game.guess` | `{"game_id":"uuid", "statement_id":"s2"}` | yes | One Truth, Two Lies only, during `guessing`. Each person marks which of the partner's three statements is true. One guess per round; repeating the same guess is idempotent, changing it is rejected. The partner only sees that a guess arrived until both are in. |
| `game.nhie.answer` | `{"game_id":"uuid", "answer":"have"\|"never"}` | yes | Never Have I Ever only, during `answering`. Each person privately answers the open prompt once. Repeating the same answer is idempotent; changing it is rejected. The partner only sees that an answer arrived until both are in, then both answers reveal together. |
| `game.nhie.next` | `{"game_id":"uuid"}` | yes | Never Have I Ever only, during `reveal`. Either person advances to the next prompt without waiting for the reveal timer. The server ignores it outside `reveal`, so a duplicate tap is harmless. |
| `game.resolve` | `{"game_id":"uuid"}` | yes | A safe client nudge at a deadline. UNO: resolve the 10-second mode vote, or auto-draw/pass an expired turn. Truth or Dare: resolve the 5-second format vote. Red Flag / Green Flag: close the 10-second statement if it is still open. One Truth, Two Lies: close an expired writing, guessing or reveal phase. Never Have I Ever: close an expired answering or reveal phase. The server ignores it before the deadline or outside the matching phase, so calling it twice is harmless. |
| `game.draw` | `{"game_id":"uuid", "mode":"truth"\|"dare"}` | yes | Truth or Dare only, during `choosing`. The taker picks truth or dare. A `curated` game deals three cards for the giver; a `custom` game opens the giver's writing box. Moves to `giving`. |
| `game.choose` | `{"game_id":"uuid", "prompt_id":"uuid"}` or `{"game_id":"uuid", "custom_text":"..."}` | yes | Truth or Dare only, during `giving`. Curated: the giver picks one dealt card. Custom: the giver writes the prompt (1–180 characters, no links/handles/contact details). Moves to `answering`. |
| `game.answer` | `{"game_id":"uuid", "text":"..."}` | yes | Truth or Dare only, during `answering`. Only the taker may answer. The answer is 1–500 characters, stays inside the game panel, and closes the round; roles swap and the next round opens with a new choice. No links/handles/contact details. |
| `game.pass` | `{"game_id":"uuid"}` | yes | Truth or Dare only, during `answering`. The taker passes privately. No penalty; the round closes and roles swap. |
| `game.nudge` | `{"game_id":"uuid"}` | yes | Truth or Dare only. Sends a gentle `game.nudged` event to the other person. Rate-limited to once every 30 s. |
| `game.doodle.live` | `{"game_id":"uuid", "round":1, "stroke_id":0, "seq":0, "color":"#17160f", "width":8, "tool":"pen", "points":[[120,240],[132,251]]}` | yes | Guess the Drawing only, while the artist is drawing. A transient chunk of the stroke in progress. It is relayed to the room but never stored, so a reconnect only restores completed strokes. `stroke_id` is unique per round and `seq` orders the chunks. Points are normalised integers 0–1000 on both axes. |
| `game.doodle.stroke` | `{"game_id":"uuid", "round":1, "stroke_id":0, "color":"#17160f", "width":8, "tool":"pen", "points":[[120,240], ...]}` | yes | Guess the Drawing only. Commits one completed stroke (1–600 points). Only the artist may draw. The stored stroke survives reconnect and is replayed on the partner's canvas. Duplicate stroke ids are idempotent. |
| `game.doodle.undo` | `{"game_id":"uuid", "round":1}` | yes | Guess the Drawing only, during `drawing`. Removes the artist's last committed stroke. Only the artist may undo. |
| `game.doodle.clear` | `{"game_id":"uuid", "round":1}` | yes | Guess the Drawing only, during `drawing`. Clears every committed stroke. Only the artist may clear. |
| `game.doodle.guess` | `{"game_id":"uuid", "round":1, "text":"pizza"}` | yes | Guess the Drawing only, during `drawing`. Only the guesser may guess. The server normalises the text and checks it against the secret word and its aliases; a client can never claim a win. A correct guess closes the round immediately. |
| `game.doodle.skip` | `{"game_id":"uuid", "round":1}` | yes | Guess the Drawing only, during `drawing`. The artist gives up on the word; the round closes as missed and the reveal opens. |
| `game.doodle.next` | `{"game_id":"uuid", "round":1}` | yes | Guess the Drawing only, during `reveal`. Either person advances without waiting for the reveal clock. A stale round is a harmless conflict. |
| `game.doodle.peek` | `{"game_id":"uuid", "round":1}` | yes | Guess the Drawing only. The artist asks for the secret word on their own connection. The server replies with a targeted `game.doodle.word` event; the word is never placed in a room event before the reveal. Rate-limited. |
| `game.uno.mode` | `{"game_id":"uuid", "mode":"basic"\|"stacking"}` | yes | UNO only, during `mode_vote`. Each person votes once and cannot change it. Both the same wins; different votes are decided by whoever voted first. A lone vote wins at the deadline; no votes fall back to `basic`. As soon as both votes are in, the server deals the hands and starts play. |
| `game.uno.play` | `{"game_id":"uuid", "card_id":"r7a", "color":"red"}` | yes | UNO only, during `playing`, on your turn. `card_id` must already be in your hand; the server owns colour, symbol and stacking legality. `color` is required only for a wild or wild draw four and must be one of `red`, `yellow`, `green`, `blue`. A number, skip, reverse or draw card is refused while a draw is pending unless it legally stacks. The client never sends a hand, a draw pile or a winner. |
| `game.uno.draw` | `{"game_id":"uuid"}` | yes | UNO only, during `playing`, on your turn. With no pending draw, draw one card; a playable drawn card waits for `game.uno.play` or `game.uno.pass`, an unplayable one ends the turn. With a pending draw, take the whole stack, clear it and give the turn back to the last person who stacked. In `basic` mode a draw card is resolved automatically by the server. |
| `game.uno.pass` | `{"game_id":"uuid"}` | yes | UNO only, after you drew a playable card. Keep it and end your turn. Calling it without a drawn card is a conflict; a duplicate tap is harmless after the turn moves. |
| `game.leave` | `{"game_id":"uuid"}` | yes | Either participant ends the open invite or game at any time. The chat is unaffected. |

### Report categories

`harassment`, `hate`, `sexual`, `spam`, `scam`, `self_harm`, `other`.
`note` is optional, maximum 500 characters.

## 4. Server → client events

| Event | Payload | Notes |
|---|---|---|
| `hello.ack` | `{server_time, session:{display_name,id}, consent_current, active_match?}` | Sent after a valid `hello`. `active_match` is a snapshot when a match survived a disconnect and includes `game?` when a board is still open. If there is no active match but the session is still waiting in the queue, a `queue.joined` event follows. |
| `match.resumed` | `{match_id, partner:{display_name, online, vibe}, context?, started_at, messages:[...], game?}` | Sent right after `hello.ack` when the session had an active match. Messages are the last 50, oldest first. `game` is present when an in-chat game invite or board is still open. |
| `pong` | `{server_time}` | Reply to `ping`. |
| `ack` | `{for, accepted, server_ts}` | Echo of the client seq. |
| `queue.joined` | `{position, queued_at, online_count}` | Sent in reply to `queue.join` when no partner was found yet, or after `hello.ack` when a reconnect found the session still waiting in the queue. |
| `queue.left` | `{}` | Confirms `queue.leave`. |
| `queue.matched` | `{match_id, partner:{display_name, online, vibe}, context?, started_at, messages:[...]}` | Both people receive this for a queue match. `messages` is usually empty. |
| `connection.matched` | Same shape as `queue.matched`, with `context.connection:true` | Sent instead of `queue.matched` when a saved connection opens a private room. |
| `chat.message` | `{message_id, client_msg_id, sender, body, ts, seq}` | `sender` is `"you"` or `"stranger"`, resolved per connection. Echoed to both. `client_msg_id` lets the sender reconcile optimistic UI. |
| `chat.typing` | `{is_typing}` | Sent to both; clients ignore their own. |
| `chat.ended` | `{match_id, reason, by, ended_at, rating_eligible, rating_reason?, from_connection?}` | `reason`: `left`, `partner_lost`, `reported`, `blocked`, `timeout`, `shutdown`. `by`: `you`, `stranger`, or `system`. `from_connection` is `true` for a room opened by a saved connection. |
| `vibe.rated` | `{match_id, verdict, tags, already_rated, spark?}` | Confirms the sender's own note. `spark` is present only when this note completed a mutual yes. |
| `spark.created` | `{match_id, partner:{display_name}, expires_at}` | Mutual yes. Sent to both people; a one-sided yes sends nothing. |
| `connection.ready` | `{connection_id, match_id, partner:{display_name}}` | Both people kept the Spark. Sent to both user channels; the lobby can now show the saved link. `match_id` is the Spark's source match. |
| `game.invited` | `GameView` | A fresh invite. Both people receive it; the guest can accept or decline. |
| `game.started` | `GameView` | The guest accepted. Connect 4 and Tic Tac Toe start their board with the host to move; UNO enters its 10-second mode vote; Truth or Dare enters `mode_vote`; Red Flag / Green Flag opens its first 10-second statement; One Truth, Two Lies opens its first writing round; Never Have I Ever opens its first answering round; Guess the Drawing opens round one with the host as the artist. The invite and shared state never carry the secret word. |
| `game.state` | `GameView` | A column or cell, vote, format lock, truth/dare choice, card, prompt, answer, pass, flag choice, statement set, guess, Never Have I Ever answer or next-prompt action, doodle guess/skip/next/timeout, UNO play/draw/pass/mode lock, or other accepted action produced a new state. Both people receive the new state. A Red Flag / Green Flag state never carries either person's choice for the open statement, a One Truth, Two Lies writing state never carries either person's sentences, a Never Have I Ever answering state never carries either person's answer, a Guess the Drawing drawing state never carries the secret word, and an UNO state is delivered separately to each person so it only ever carries that person's hand. |
| `game.nudged` | `{game_id, by_session_id}` | Truth or Dare only. A nudge from the other person; clients ignore their own. |
| `game.doodle.live` | `{game_id, round, stroke_id, seq, color, width, tool, points, author_session_id}` | Guess the Drawing only. The artist's in-progress stroke chunk. Transient: never stored, so a refresh mid-stroke loses only that unfinished stroke. Clients ignore their own echo. |
| `game.doodle.stroke` | `{game_id, round, stroke_id, color, width, tool, points, author_session_id}` | Guess the Drawing only. A completed stroke is now part of the authoritative drawing. Clients ignore their own echo because they already drew it locally; the partner replaces the matching live draft with this final stroke. |
| `game.doodle.undo` | `{game_id, round, stroke_id}` | Guess the Drawing only. The artist removed one committed stroke. Clients remove the matching stroke from their canvas. |
| `game.doodle.clear` | `{game_id, round}` | Guess the Drawing only. The artist cleared the canvas. Clients clear every stroke. |
| `game.doodle.word` | `{game_id, round, word, category}` | Guess the Drawing only. Targeted at the artist's own connection, never the room. Carries the secret word while the artist is drawing. It is also included in the artist's reconnect snapshot. |
| `game.result` | `GameView` plus `reason` (`finished`, `declined`, `left`, `timeout`, `expired`, `error`) | The game closed or completed. Custom prompts, answers, drawings, guesses and secret words are already scrubbed from the stored state. The conversation continues. |
| `presence.update` | `{online, grace_seconds}` | The stranger lost or regained their socket. |
| `error` | `{code, message, retryable, for_seq?, retry_after_ms?}` | Never closes unless documented. |
| `session.replaced` | `{replaced_by, connection_id}` | Internal pub/sub event. The stale socket closes `4005`. New sockets ignore it. |

### GameView

Common shape for all in-chat games (Connect 4 example):

```json
{
  "game_id": "uuid",
  "game": "connect4",
  "status": "active",
  "board": [0, 0, 0, 0, 0, 0, 0],
  "moves": 0,
  "host_session_id": "uuid",
  "guest_session_id": "uuid",
  "turn_session_id": "uuid",
  "winner_session_id": null,
  "turn_deadline_at": "2026-12-11T18:00:00Z",
  "started_at": "2026-12-11T17:58:00Z",
  "ended_at": null,
  "truth_or_dare": null,
  "red_green_flag": null,
  "two_lies": null,
  "never_have_i_ever": null,
  "guess_the_drawing": null,
  "uno": null
}
```

`status` is `invited`, `active`, `won`, `draw`, `declined`, `abandoned` or
`completed` (Truth or Dare, Red Flag / Green Flag, One Truth, Two Lies and
Never Have I Ever). `won` and `draw` close a board game (Connect 4, Tic Tac
Toe, or Guess the Drawing) — Guess the Drawing uses the same statuses for its
points result, with `winner_session_id` set for a win and `null` for a tie.
UNO closes with `won` for the player who emptied their hand and `abandoned`
when repeated turn timeouts end the game; its `uno.end_reason` says which.
`completed` closes a cooperative game. The client never sends a board, prompt
text for a dealt card, a flag choice, two-lies statement text for someone else,
a Never Have I Ever answer for the partner, a drawing winner, a secret word, or
an UNO hand.

#### Connect 4

`board` is 42 integers, row-major from the bottom row: index `row * 7 + column`,
`0` empty, `1` host, `2` guest. `truth_or_dare`, `red_green_flag`, `two_lies` and
`never_have_i_ever` are `null`.

#### Tic Tac Toe

`board` is 9 integers in reading order: index `row * 3 + column`, `0` empty,
`1` host (X), `2` guest (O). The host draws first. `winner_session_id` carries
the winner of a `won` board; it is `null` for a draw. `truth_or_dare`,
`red_green_flag`, `two_lies` and `never_have_i_ever` are `null`.

Every move is one `game.cell` with a single square. The server rejects an
occupied square with `GAME_CELL_TAKEN`, rejects a move by the person whose turn
it is not with `GAME_NOT_YOUR_TURN`, and detects three in a row or a full-board
draw. The client can request a square, never a winner or a board.

#### Guess the Drawing

`board` is `[]`, `truth_or_dare`, `red_green_flag`, `two_lies` and
`never_have_i_ever` are `null`, and `guess_the_drawing` carries the
authoritative round. The host draws first, then the guest, alternating for four
rounds by default. Each round has three phases:

- `drawing` — the artist sees the secret word, draws on a shared canvas and may
  undo or clear. The guesser sees the same canvas plus a category, the letter
  count and a partial hint (the first letters appear halfway through), and
  types guesses. The word is never in the shared `GameView` during this phase.
- `reveal` — the word, the result and the points are visible to both. Either
  person may advance immediately; the server advances at the deadline.
- `complete` — the final scores. This state is scrubbed of drawings, guesses
  and words before it is stored or published, and the outer game status becomes
  `won` or `draw`.

```json
{
  "round": 1,
  "max_rounds": 4,
  "phase": "drawing",
  "artist_session_id": "uuid",
  "guesser_session_id": "uuid",
  "category": "Food",
  "word": null,
  "word_length": 5,
  "hint": "_ _ _ _ _",
  "strokes": [
    {
      "id": 0,
      "color": "#17160f",
      "width": 8,
      "tool": "pen",
      "points": [[120, 240], [128, 252]]
    }
  ],
  "guesses": [
    { "session_id": "uuid", "text": "burger", "correct": false }
  ],
  "host_score": 0,
  "guest_score": 0,
  "reveal_reason": null,
  "guessed_by_session_id": null,
  "round_points": 0,
  "history": []
}
```

The shared `word` is `null` while the artist is drawing; it carries the answer
during `reveal`. The artist's own reconnect snapshot may include `word` while
drawing because it is addressed to that one socket. The client never sends a
word, a winning result, or a completed drawing for the partner.

A correct guess scores `100` plus up to `50` speed points, so a fast guess can
reach `150`; a missed or skipped round scores nothing. The artist rotates every
round and the higher total wins. A draw is possible. The secret word,
completed strokes, guesses and per-round words are erased when the game ends;
only the neutral round results and scores remain.

#### UNO

`board` is `[]`, `truth_or_dare`, `red_green_flag`, `two_lies`,
`never_have_i_ever` and `guess_the_drawing` are `null`, and `uno` carries the
authoritative game. The invite is mode-neutral; after the guest accepts, both
people get a **10-second mode vote**:

- `basic` — a draw card is resolved by the server immediately. Playing a Draw
  Two makes the opponent draw two and lose their turn, so the player who played
  it goes again. Wild Draw Four does the same with four cards.
- `stacking` — a Draw Two can be answered with another Draw Two; a Wild Draw
  Four can answer a Draw Two or another Wild Draw Four. The pending amount
  grows until someone takes the whole stack. The person who stacked last then
  plays again. A stack is never applied to a hand silently.

Matching votes win, a split goes to whoever voted first, a lone vote wins at the
deadline, and no votes fall back to `basic`. The server deals only when the mode
locks, so an invite or a vote frame never contains a card.

```json
{
  "mode": "stacking",
  "phase": "playing",
  "votes": [
    { "session_id": "uuid", "mode": "stacking" }
  ],
  "mode_reason": "agreed",
  "hand": [
    { "id": "r7a", "color": "red", "kind": "number", "value": 7 },
    { "id": "w4c", "color": null, "kind": "wild_draw_four", "value": null }
  ],
  "hand_count": 2,
  "opponent_hand_count": 6,
  "top_card": { "id": "g5a", "color": "green", "kind": "number", "value": 5 },
  "active_color": "green",
  "draw_pile_count": 63,
  "discard_count": 17,
  "turn_session_id": "uuid",
  "pending_draw": 0,
  "pending_kind": null,
  "drawn_card_id": null,
  "can_draw": true,
  "can_pass": false,
  "playable_card_ids": ["r7a"],
  "winner_session_id": null,
  "end_reason": null,
  "cards_left": { "host_session_id": 2, "guest_session_id": 6 },
  "history": [
    {
      "by": "uuid",
      "kind": "play",
      "card": { "id": "g5a", "color": "green", "kind": "number", "value": 5 },
      "color": "green",
      "pending_draw": 0
    }
  ]
}
```

`phase` is `mode_vote`, `playing` or `complete`. `mode` is `null` only during
the vote. `hand` is the viewer's own cards and is never the partner's hand;
`opponent_hand_count` is the only partner information in the frame. The server
publishes UNO state on each person's private `user_channel`, not the shared room
channel, and a reconnect snapshot is built for that one session.

Rules the server owns:

1. One 108-card deck: per colour one 0, two each of 1–9, two Skip, two Reverse
   and two Draw Two, plus four Wild and four Wild Draw Four. Seven cards each;
   the first discard is a number card so nobody starts on an action effect. The
   host moves first.
2. A card is legal when it matches the active colour, matches the top number or
   action symbol, or is a wild. A Wild or Wild Draw Four needs a colour choice
   in the same action. Wild Draw Four is always legal; there is no challenge.
3. With two players, Skip and Reverse both skip the opponent, so the player who
   played one goes again. A wild just changes the colour and passes the turn.
4. In `basic`, a Draw Two or Wild Draw Four makes the opponent draw
   immediately and returns the turn to the player who played it. In `stacking`,
   it creates a `pending_draw`; the opponent may stack a legal draw card or
   `game.uno.draw` to take the whole amount. Taking the stack returns the turn
   to the last person who stacked.
5. On your turn you may play a legal card or draw one. A drawn card that is
   playable waits for `game.uno.play` or `game.uno.pass`; one that is not
   playable ends the turn immediately. You cannot draw again while a drawn card
   is waiting. If the draw pile is empty, the discard pile is reshuffled except
   for the top card.
6. Emptying your hand wins immediately. UNO is called automatically at one
   card; there is no penalty window. A final draw card does not need to be
   resolved against the opponent before the result is published.
7. Each turn lasts `UNO_TURN_SECONDS` (default 60). An expired turn auto-draws
   and passes (or takes a pending stack). Four combined timeouts abandon the
   game with `reason:"timeout"` instead of keeping an idle table alive forever.
8. The completed state is scrubbed of both hands, the draw pile and play
   history; `cards_left`, the final top card, `active_color`, the mode, the
   turn count and the winner remain for the recap. An UNO game is unranked,
   unrated and never creates a Spark or connection.

#### Truth or Dare

`board` is `[]`, `winner_session_id` is `null`, `red_green_flag`, `two_lies` and
`never_have_i_ever` are `null`, and `truth_or_dare` carries the
authoritative game. A game has a **format** and each round has a **kind**:

- `format` is `custom` (the giver writes the prompt) or `curated` (the server
  deals three cards). It is `null` only during `mode_vote`.
- `mode` on a prompt/history entry is the round kind: `truth` or `dare`.

The guest is the first taker and the host gives first; roles swap after every
completed or passed round. The taker chooses truth or dare, the giver sees that
choice and then writes or picks the prompt, and the taker answers inside the
panel. The round does not move back to the chat composer.

```json
{
  "tone": "playful",
  "round": 2,
  "max_rounds": 6,
  "phase": "answering",
  "format": "custom",
  "mode_reason": "first_vote",
  "votes": [
    { "session_id": "uuid", "format": "custom" },
    { "session_id": "uuid", "format": "curated" }
  ],
  "giver_session_id": "uuid",
  "taker_session_id": "uuid",
  "round_mode": "truth",
  "options": [],
  "prompt": {
    "id": "custom",
    "mode": "truth",
    "text": "What is something you find attractive that has nothing to do with looks?",
    "source": "custom"
  },
  "history": [
    {
      "round": 1,
      "mode": "dare",
      "prompt_text": "Send a flirty line that would make someone blush.",
      "prompt_source": "deck",
      "answer_text": "You just made my whole day better.",
      "status": "answered",
      "giver_session_id": "uuid",
      "taker_session_id": "uuid"
    }
  ],
  "completed_rounds": 1,
  "passes": 0
}
```

`phase` is `mode_vote`, `choosing`, `giving`, `answering` or `complete`.

- **`mode_vote`** runs for 5 seconds after the guest accepts. `game.vote` locks a
  person's format immediately. When both votes are in, the server resolves
  without waiting: matching votes win; different votes use the first voter's
  format (`mode_reason: "agreed"` / `"first_vote"`). If the deadline passes,
  a lone vote wins (`"only_vote"`) and no votes fall back to `curated`
  (`"default"`). Clients may call `game.resolve` at the deadline; the server
  checks the stored deadline and ignores early calls. The maintenance sweep is
  the fallback if both clients are gone. The format lock opens `choosing`.
- **`choosing`**: only `taker_session_id` may `game.draw`. The taker picks
  truth or dare. A `curated` draw deals three cards immediately so the giver
  can see them; a `custom` draw leaves `options` empty and the client opens the
  giver's 180-character writing box. The phase moves to `giving`; the choice is
  final for the round.
- **`giving`**: only `giver_session_id` may `game.choose`. The giver sees the
  taker's `round_mode` and either picks one dealt card (`curated`) or writes the
  prompt (`custom`). The accepted prompt moves the phase to `answering`.
- **`answering`**: only `taker_session_id` may `game.answer` or `game.pass`.
  The answer is 1–500 characters and is shown to both people in the panel.
  An answer closes the round (`status: "answered"`); a pass closes it privately
  (`status: "passed"`). Roles swap and the next round opens in `choosing`.
- **`complete`**: the last round closed. `giver_session_id` and
  `taker_session_id` are `null`; the recap keeps `completed_rounds` and
  `passes` only.

Timers are on `turn_deadline_at`: 5 seconds to vote, 3 minutes to choose truth
or dare, 3 minutes to give, and 5 minutes to answer. A choosing, giving or
answering timeout records `status: "timeout"`, counts as a pass, and swaps
roles; the final timeout completes the game. A timeout never freezes the chat.

**Ephemeral by design.** While the game is active, `history` powers the running
transcript inside the panel and survives a reconnect. On completion, leave,
decline, expiry, an error, or when the conversation ends, the server scrubs
custom prompts, answers and the transcript from `games.state` before publishing
the result. The recap is counts only; nothing is kept for the chat or a later
reconnect. A completed game is not ranked and never changes rating or Spark
eligibility.

#### Red Flag / Green Flag

`board` is `[]`, `winner_session_id` is `null`, `truth_or_dare` is `null`, and
`red_green_flag` carries the authoritative game:

```json
{
  "round": 2,
  "max_rounds": 6,
  "phase": "voting",
  "statement": {
    "id": "rgf-07",
    "text": "They apologise without adding a 'but'."
  },
  "answered_session_ids": ["uuid"],
  "counted_rounds": 1,
  "matched_rounds": 0,
  "match_percentage": null,
  "results": []
}
```

`phase` is `voting` or `complete`. A game is six short relationship-behaviour
statements by default (configurable from 5 to 7). Both people see the same
statement at the same time and have 10 seconds to privately lock **red flag** or
**green flag** with `game.flag`.

- The server advances as soon as both choices are in. `answered_session_ids`
  says who has locked in, never what they chose. The open statement is the only
  statement text in the view.
- If the deadline passes first, the round is recorded as `missed` and does not
  count toward the score. A late choice receives `GAME_TURN_ENDED` and the new
  state. Clients may call `game.resolve` at the deadline; the server checks the
  stored deadline and ignores early calls.
- `counted_rounds` is the number of statements where both people answered.
  `matched_rounds` and `match_percentage` stay hidden (0 and `null`) until
  `phase` is `complete`, so the result is a reveal, not a running score.
- On completion, `match_percentage` is `round(100 * matched_rounds /
  counted_rounds)`, or `null` when nobody answered both sides of any statement.
  `results` has one entry per statement: `matched`, `different` or `missed`.
  `statement` is `null`.
- The curated deck is server-owned. No free text, links, photos, or contact
  details enter this game, and no choice, statement text, or partial score is
  published to the partner while the game is open.

The game is unranked and never changes rating or Spark eligibility. On
completion, leave, decline, expiry, an error, or when the conversation ends, the
server scrubs the statement text, the private choices, and the seats from
`games.state` before publishing the result. The recap keeps `max_rounds`,
`counted_rounds`, `matched_rounds`, `match_percentage` and `results` only.

#### One Truth, Two Lies

`board` is `[]`, `winner_session_id` is `null`, `truth_or_dare`,
`red_green_flag` and `never_have_i_ever` are `null`, and `two_lies` carries the
authoritative game:

```json
{
  "round": 2,
  "max_rounds": 5,
  "phase": "guessing",
  "topic": { "id": "tl-01", "text": "your favourite food" },
  "submitted_session_ids": ["uuid", "uuid"],
  "sets": [
    {
      "author_session_id": "uuid",
      "statements": [
        { "id": "s2", "text": "..." },
        { "id": "s1", "text": "..." },
        { "id": "s3", "text": "..." }
      ],
      "truth_id": null
    }
  ],
  "guessed_session_ids": ["uuid"],
  "guesses": [],
  "host_score": 0,
  "guest_score": 0,
  "history": []
}
```

`phase` is `writing`, `guessing`, `reveal` or `complete`. A game has five rounds
by default (configurable from 3 to 7). Each round deals one curated, non-sensitive
topic such as food, habits or small talents.

- **Writing.** Both people get 90 seconds to write exactly three statements
  about the topic. The three boxes are **truth, lie, lie**: the first entry is
  their truth and the other two are lies. The server trims, validates and
  shuffles the three before they are shown to the partner, so position never
  gives the answer away. `submitted_session_ids` says who has submitted, never
  what they wrote; `sets` is empty during this phase.
- **Guessing.** When both sets are in, the server exposes both sets with shuffled
  statements but **no `truth_id`**. Each person gets 30 seconds and one guess at
  which of the partner's statements is true. `guessed_session_ids` says who has
  guessed; the partner's `statement_id` is hidden until the reveal. A guess is
  final for the round.
- **Reveal.** When both have guessed, `truth_id` is filled for both sets,
  `guesses` carries `{session_id, statement_id, correct}` and the round is
  scored. Each correct guess is one point. The reveal lasts 7 seconds, then the
  next topic is dealt automatically.
- **Timeouts.** A writing deadline with a missing set records a `missed` round:
  both score zero and the text is dropped. A guessing deadline resolves with the
  guesses already in; a missing guess is simply wrong, so a lone correct guess
  still scores. A reveal deadline advances to the next round. Clients may call
  `game.resolve` at the deadline; the server checks the stored deadline and
  ignores early calls.
- **Scores.** `host_score` and `guest_score` count correct guesses out of
  `max_rounds`. `history` has one entry per closed round:
  `{round, host_correct, guest_correct, status}` where `status` is `scored` or
  `missed`. Scores and history are safe to publish because they contain no
  statement text or hidden choice.
- **Text safety.** Each statement is 2–90 characters after trimming, plain text
  only. Control characters, newlines, links, handles, emails, phone numbers and
  contact-app names are rejected. The three statements in a set must be distinct.
  Empty inputs never reach the server, and the server re-validates every entry.

The game is unranked and never changes rating or Spark eligibility. On
completion, leave, decline, expiry, an error, or when the conversation ends, the
server scrubs the topic, both statement sets, guesses and seats from
`games.state` before publishing the result. The recap keeps `max_rounds`,
`host_score`, `guest_score` and the per-round correctness history only.

#### Never Have I Ever

`board` is `[]`, `winner_session_id` is `null`, `truth_or_dare`,
`red_green_flag` and `two_lies` are `null`, and `never_have_i_ever` carries the
authoritative game:

```json
{
  "tone": "playful",
  "round": 3,
  "max_rounds": 8,
  "phase": "reveal",
  "prompt": {
    "id": "nhie-playful-07",
    "tone": "playful",
    "text": "laughed at the wrong moment"
  },
  "answered_session_ids": ["uuid", "uuid"],
  "answers": [
    { "session_id": "uuid", "answer": "have" },
    { "session_id": "uuid", "answer": "never" }
  ],
  "result": "one_has",
  "both_have_rounds": 1,
  "one_has_rounds": 1,
  "both_never_rounds": 0,
  "missed_rounds": 0,
  "history": [
    { "round": 1, "result": "both_have" },
    { "round": 2, "result": "both_never" },
    { "round": 3, "result": "one_has" }
  ]
}
```

`phase` is `answering`, `reveal` or `complete`. A game has eight prompts by
default (configurable from 3 to 10) from a curated deck in one of three tones:
`cozy`, `playful` or `bold`. The host picks the tone with the invite. Prompt
text is the completion only; clients render it after “Never have I ever ”.

- **Answering.** Both people see the same prompt for 20 seconds. Each privately
  answers `have` ("I have") or `never` ("Never have I"). `answered_session_ids`
  says who has locked in, never what they chose. `answers` is empty and `result`
  is `null` until both are in, so a modified client cannot read the partner's
  answer from an intermediate frame. Repeating the same answer is an idempotent
  retry; changing it is rejected.
- **Reveal.** When both answers are in, the server publishes both `answers`
  together with one `result`: `both_have`, `one_has` or `both_never`. This is
  the shared moment the game exists for; neither answer is shown anywhere before
  it. The reveal lasts 12 seconds. Either person may advance immediately with
  `game.nhie.next`; otherwise it advances at the deadline.
- **Timeouts.** If the answering clock expires before both answers are in, the
  round is recorded as `missed` and the partial answer is **never revealed**. A
  reveal timeout advances to the next prompt. A timeout never freezes the chat.
  Clients may call `game.resolve` at the deadline; the server checks the stored
  deadline and ignores early calls, and the maintenance sweep is the fallback.
- **Recap.** `both_have_rounds`, `one_has_rounds`, `both_never_rounds` and
  `missed_rounds` are derived from `history`, which has one
  `{round, result}` entry per closed round. There is no winner and no
  percentage: the recap is a conversation summary, not a score. A missed round
  is also kept in `history` but has no answers.
- **Safety.** Every prompt is curated and text-only. No free text, links,
  photos, contact details or location enter the game. The deck avoids sexual,
  illegal, medical, appearance, family-conflict and money topics. The game is
  unranked and never changes rating or Spark eligibility.
- **Ephemeral by design.** On completion, leave, decline, expiry, an error, or
  when the conversation ends, the server scrubs the prompt sequence, both
  answers and the seats from `games.state` before publishing the result. The
  recap keeps the tone, `max_rounds`, counts and per-round result kinds only.

### Partner object

`partner` appears in `match.resumed`, `queue.matched`, `connection.matched`, and `hello.ack.active_match`:

```json
{
  "display_name": "moonfox",
  "online": true,
  "vibe": {
    "interests": ["Music", "Films & TV", "Games"],
    "intent": "just chatting",
    "mood": "cozy"
  }
}
```

`vibe` is display-ready (labels, not slugs) and is always present; a session that
skipped vibe onboarding sends empty interests and `null` intent/mood. Vibe is a
conversation starter, not a profile: it is never searchable or public outside the
current match.

### Match context

`context` is an optional object on `queue.matched`, `connection.matched`,
`match.resumed`, and `hello.ack.active_match`. The launch contract is one human
sentence:

```json
{ "summary": "You both like Music and Films & TV." }
```

It never contains a compatibility percentage, score, gender, or location. When the
queue picked a wildcard pair the sentence is
`"A wildcard match — different vibes, same curiosity."`. For a room opened from a
saved connection it also carries `"connection": true`, which is the only marker the
client uses to show the kept-chat state. Clients may omit `context` if `null`.

### Post-chat notes and Spark

After a match ends, each person may send **one private note** about the vibe:

- `verdict`: `would` ("would talk again"), `unsure`, or `no`.
- `tags`: zero to two slugs from the curated stamp list below. Tags are positive only;
  there is no free text, no star rating, and no negative tag.

Curated stamp slugs and labels:

| Slug | Label |
|---|---|
| `funny` | Funny |
| `great-listener` | Great listener |
| `wholesome` | Wholesome |
| `chaotic-good` | Chaotic good |
| `deep` | Deep |
| `calm` | Calm |
| `bold` | Bold |
| `game-master` | Game master |
| `kind` | Kind |
| `interesting` | Interesting |

Rules enforced by the server, not the client:

1. The match must be `ended` and the sender must be a participant.
2. The chat lasted at least 3 minutes and **each** person sent at least 5 messages.
3. No report or block exists on that match.
4. The sender's session is at least 1 hour old, or has completed 3 chats.
5. At most 20 notes per session per UTC day.
6. One note per `(match_id, session)`; a retry returns the stored note with
   `already_rated: true` and never creates a second row.
7. A room opened from a saved connection is never rated. Keeping the connection
   already answered the Spark, so `rating_eligible` is false with
   `rating_reason: "connection_chat"`.

`chat.ended` carries the server's eligibility decision so the client can show or
hide the note card without guessing: `rating_eligible` is a boolean, and
`rating_reason` is present only when false. Reasons are stable short codes:
`too_short`, `too_few_messages`, `reported`, `blocked`, `still_active`,
`new_session`, `already_rated`, `not_participant`, `no_match`,
`connection_chat`.

The other person is **never** told the verdict or tags. If both verdicts are
`would`, the server creates a Spark row (7-day expiry) and sends `spark.created`
to both user channels. If one says `would` and the other says `unsure` or `no`,
no event, notification, or reveal happens — ever. A Spark carries no tags and no
verdict of the counterpart.

A Spark is an **offer**, not a saved connection. Each person can keep it privately;
keeping is not shown to the other person until both have kept it. Section 8 covers
the keep, ring, removal, and streak contract.

The sender's own note is echoed as `vibe.rated`. It is the only place the sender
sees their own tags after submitting. Received stamps are aggregated on the
anonymous session and returned by `GET /v1/sessions/me` as `session.stamps`
(max 3, ordered by a 90-day half-life) and `session.stamp_count`; the latest
unexpired Spark is returned as `me.spark`. Both are private to the session.

### `chat.message` ordering

`seq` in the payload is the per-match message sequence assigned by PostgreSQL.
Clients sort by `seq`, not by arrival time. Optimistic messages without a `seq`
render immediately and are replaced when the server echo arrives.

## 5. Error codes

| Code | Retryable | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | no | Frame shape or field is invalid. |
| `UNKNOWN_EVENT` | no | Type is not in this document. |
| `NOT_AUTHENTICATED` | no | Session cookie is missing, ended or expired. |
| `CONSENT_REQUIRED` | no | A current legal document has not been accepted. Call `POST /v1/sessions/consent`, then retry. |
| `RATE_LIMITED` | yes | Too many events. `retry_after_ms` is present. |
| `ALREADY_MATCHED` | no | You are already in a match; the server sends `match.resumed` instead. |
| `NOT_IN_QUEUE` | no | `queue.leave` when not queued. |
| `NOT_IN_MATCH` | no | Chat action without an active match. |
| `MATCH_ENDED` | no | The match was already ended. |
| `NO_MATCH` | no | Reconnect race: the match is gone. |
| `RATING_NOT_ELIGIBLE` | no | The match or session does not meet the post-chat note rules. `details.reason` carries the stable code. |
| `SPARK_NOT_FOUND` | no | Keep called for a match the session has no Spark for. |
| `SPARK_EXPIRED` | no | The Spark's 7-day offer window has passed. |
| `CONNECTION_NOT_FOUND` | no | Connection missing, not yours, or a pending keep you do not own. |
| `CONNECTION_UNAVAILABLE` | no | The connection is frozen/ended, the partner is unavailable, or a block exists. |
| `CHAT_ACTIVE` | no | Removing a connection while a room from it is still active. |
| `PARTNER_BUSY` | yes | Ring: the partner is already in another chat. |
| `PARTNER_AWAY` | yes | Ring: the partner is not online. |
| `SOCKET_REQUIRED` | yes | Ring or matching needs a live socket. |
| `FEATURE_DISABLED` | yes | The server paused this surface; other surfaces still work. |
| `GAME_ALREADY_OPEN` | no | One invite or board is already open in this chat. |
| `GAME_NOT_FOUND` | no | Board missing or not part of this session's match. |
| `GAME_NOT_YOURS` | no | Only the invited guest can accept or decline. |
| `GAME_NOT_YOUR_TURN` | no | The other person is the giver, taker or board player this turn. |
| `GAME_COLUMN_FULL` | no | That column has no empty cell. |
| `GAME_CELL_TAKEN` | no | That Tic Tac Toe square already has a mark. |
| `GAME_TIMED_OUT` | no | The turn deadline passed; the board closed. |
| `GAME_EXPIRED` | no | The invite window passed; ask again. |
| `GAME_PHASE` | no | That action does not belong to the current phase. |
| `GAME_OPTION_INVALID` | no | Unknown mode or format option. |
| `GAME_VOTE_INVALID` | no | Duplicate, changed, or non-participant vote. |
| `GAME_VOTE_CLOSED` | no | The five-second format vote already resolved. |
| `GAME_CHOICE_INVALID` | no | Duplicate, changed, or unknown red/green choice. |
| `GAME_PROMPT_INVALID` | no | Custom prompt is empty, too long, or carries a link/handle/contact detail. |
| `GAME_ANSWER_INVALID` | no | Answer is empty, too long, or carries a link/handle/contact detail. |
| `GAME_TURN_ENDED` | yes | The deadline closed that turn; render the new state. |
| `GAME_UNAVAILABLE` | no | The board is finished, closed, or the chat ended. |
| `FORBIDDEN` | no | Not a participant in that match. |
| `INTERNAL` | yes | Unexpected server error. |
| `SERVICE_UNAVAILABLE` | yes | Redis or the database is unavailable. |

## 6. Close codes

| Code | Meaning |
|---|---|
| `4001` | Idle timeout. Reconnect and send `hello`. |
| `4002` | Session missing/ended/expired, or origin rejected. Create a new session. |
| `4003` | Rate limited; reconnect later with backoff. |
| `4004` | Server shutting down; reconnect with backoff. |
| `4005` | This session was replaced by another socket. Do not auto-reconnect. |
| `4006` | Protocol violation (bad first frame, too many invalid frames). |
| `1013` | Service unavailable (Redis/database). Retry with backoff. |

## 7. Matching flow

```text
Browser A                     Server                       Browser B
   |--- queue.join -------------->|                              |
   |<-- ack ---------------------|                              |
   |<-- queue.joined ------------|                              |
   |                             |<------------ queue.join -----|
   |                             |--- queue.matched ----------->|
   |<-- queue.matched -----------|                              |
   |--- chat.message ----------->|-- persist ------------------>|
   |<-- chat.message ------------|<----------- chat.message ----|
   |--- chat.end --------------->|-- end match ---------------->|
   |<-- chat.ended --------------|-- chat.ended --------------->|
```

1. A queued browser waits in a Redis sorted set. A joining session inspects a
   short FIFO window (at most 12), discards anyone who fails the hard safety,
   block, or mutual preference filters, then claims the best compatibility
   score. Unselected people keep their original place. Safe Lane adds a private
   queue head start; neither the flag nor gender ever reaches the wire.
2. A match is a PostgreSQL row with two distinct sessions and status `active`.
   Redis only carries the transient queue and the "which match is this session
   in" pointer.
3. Either person can end it. The match status is durable; the partner sees the
   reason even if they were briefly offline.
4. If a socket drops, the partner receives `presence.update {online:false}`.
   The match survives for `MATCH_DISCONNECT_GRACE_SECONDS` (default 25 s).
   Reconnect inside the grace window and the match resumes with history.
   After the grace window the match ends with `partner_lost`.
5. A reconnect while still waiting keeps the queue place for
   `QUEUE_DISCONNECT_GRACE_SECONDS` (default 15 s). `hello.ack` reports no
   active match, then `queue.joined` replays the position and original queue
   time. The client returns to the searching screen without creating a second
   queue entry. After the grace window an offline session is removed from the
   queue, so a closed tab cannot be matched.

## 8. Saved connections

A Spark is not a connection. It is an offer both people can accept privately:

1. `POST /v1/connections/keep` with `{"match_id": "..."}` stores **only the caller's**
   keep. The response is `keeping` whether the other person has not answered yet or
   already kept first. The other person is never told.
2. When both keeps exist, one row becomes `active` and `connection.ready` is sent to
   both. Nobody is saved automatically, and a Spark still expires after 7 days if only
   one person keeps it.
3. A pending keep can be withdrawn by its owner with `DELETE /v1/connections/{id}`.
   The other person is never told, and the Spark becomes open again until it fades.
   Unowned pending keeps are not visible and cannot be deleted (`404`).
4. Three active connections (or pending offers the caller kept that have not expired)
   are the v1 limit (`CONNECTION_LIMIT`, default 3). A full list is a neutral capacity
   message, never a rejection from the other person.
5. `GET /v1/connections` lists only active links for the caller: partner display name,
   create time, streak, and best-effort online state.

### Ringing

`POST /v1/connections/{id}/ring` opens a normal private room:

- The caller must be a participant and both sessions must be online and free.
- `ALREADY_MATCHED`, `PARTNER_BUSY`, `PARTNER_AWAY`, or `SOCKET_REQUIRED` means no room
  was created. Nobody is pulled out of an active chat.
- On success both sockets receive `connection.matched` (not `queue.matched`) and enter
  a normal match room. The response only echoes the match id.
- `DELETE` is blocked while a room from that connection is active (`CHAT_ACTIVE`).

### Streak

The shared streak belongs to the connection, not one room. A UTC day counts only when
**both** people sent at least one message in a connection room that day; one message
from one side does not count. Consecutive days grow the number, a missed day resets it
to 1 when both speak again, and another message the same day never double-counts. The
streak never affects matching, safety, or access, and the UI never shows guilt copy.

### Safety and session scope

- A report freezes the connection: it disappears from both shelves, cannot be rung,
  and the Spark offer is spent. The reported person is not shown the reporter's receipt
  and is never told that a report happened. `POST /v1/connections/{id}/report` with
  `{category, note?, block}` performs this from the lobby; `block:true` severs the link.
- A block deletes the connection row outright.
- Removing an active connection is silent and final: a private tombstone keeps the
  same Spark from re-opening for either person. The other person is never told a reason.
- Connections belong to anonymous session cookies. Signing out or clearing cookies
  ends them; the UI says so. There is no offline inbox in v1.

## 9. In-chat games

In-chat games are optional and belong to one active match. They never become a
second chat surface: the board is a modal and the composer stays available
underneath.

1. `game.invite` creates one `invited` game per match with a 60-second expiry.
   An existing open game returns `GAME_ALREADY_OPEN`.
2. Only the invited guest can `game.accept` or `game.decline`. Accepting starts
   the game; declining closes it silently.
3. Connect 4 and Tic Tac Toe send a move, never a board. `game.move` drops a
   disc into a column; `game.cell` claims a square. The server validates the
   turn, rejects a full column or taken square, checks win/draw, and flips the
   turn. A client cannot claim a win.
4. Each turn has `GAME_TURN_SECONDS` (default 120). On expiry the board is
   abandoned with `reason:"timeout"`; the conversation is untouched. UNO uses
   `UNO_TURN_SECONDS` (default 60) and auto-draws instead of abandoning on the
   first expiry.
5. Any participant can `game.leave`. A finished, declined or abandoned game can
   be replaced by a fresh invite. A new match always starts without a game.
6. Ending the match abandons an open game. A reconnect restores an open invite
   or board in `hello.ack.active_match.game` and `match.resumed.game`; expired
   games are closed instead of restored. An UNO reconnect carries only that
   session's hand.
7. Games are unranked, unrated and never create a Spark or connection.
8. UNO hands are private: the room never receives either hand, and a finished
   UNO state is scrubbed of both hands, the draw pile and the play history
   before the result is stored or published.

### Truth or Dare

1. The host invites with a tone; the guest accepts. A 5-second `mode_vote` then
   picks `custom` (write your own) or `curated` (three-card deck). Each person
   votes once. Matching votes win; different votes use the first voter's format.
   A lone vote wins at the deadline; no votes fall back to the deck.
2. The guest chooses first; the host gives first. The taker picks truth or dare;
   the giver then either writes a prompt (`custom`) or picks one of the three
   dealt cards (`curated`). The taker answers inside the panel. The round closes
   on `game.answer` or `game.pass`; roles swap and the next taker chooses.
3. The panel stays open for the whole game. A prompt landing never pushes the
   answer into the chat. Closing the panel only hides it; the game keeps its
   state. `game.leave` is the explicit end and is always available.
4. Answers are 1–500 characters; custom prompts are 1–180. Both reject links,
   handles, emails and phone numbers. The curated decks are text-only: nothing
   asks for a photo, a call, contact details or leaving the app.
5. A choosing, giving or answering timeout is a private pass and swaps roles. A
   completed game keeps counts only. Leaving, declining, expiry or ending the
   match scrubs all prompt/answer text from the stored game immediately.
6. A report or block ends the match and therefore the game. Report and block stay
   in the chat menu; the game panel never hides them.

### Never Have I Ever

1. The host invites with a tone; the guest accepts. The server then deals one
   curated prompt at a time and both people see it together. There are eight
   prompts by default, configurable from 3 to 10.
2. Each person privately answers “I have” or “Never have I” with
   `game.nhie.answer`. The partner sees only that the answer is locked in.
   Repeating the same answer is harmless; changing it is rejected.
3. When both answers are in, both reveal together with one result:
   `both_have`, `one_has` or `both_never`. The reveal is the point of the game;
   neither answer appears anywhere before it. Either person can press
   `game.nhie.next` to move on, or the 12-second reveal timer advances.
4. If the 20-second answering window closes with a missing answer, the round is
   recorded as `missed` and the partial answer is never revealed. A missed round
   never freezes the chat. `game.resolve` is the safe client deadline nudge; the
   maintenance sweep is the fallback.
5. The recap keeps the counts and per-round result kinds only. There is no
   winner: the game is a conversation starter, not a scoreboard. Leaving,
   declining, expiry, an error or ending the match scrubs the prompt text and
   answers from the stored game immediately.
6. All prompts are curated, text-only and tone-sorted. Nothing asks for a photo,
   a link, contact details, a location or leaving the app. The game is unranked
   and never creates a Spark or connection.

## 10. Deliberate limitations

- Typing is ephemeral and never stored.
- Messages are text only; no photos, files or links previews in v1.
- Presence is best-effort (Redis TTL). "Online" means "a socket heartbeat was
  seen recently", not a promise of attention.
- A Redis restart empties the queue. Durable match and message history stay in
  PostgreSQL, so a restarted queue never corrupts an active conversation.
