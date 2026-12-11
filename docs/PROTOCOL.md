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
| `game.invite` | `{"game":"connect4"\|"truth_or_dare", "tone":"cozy"\|"playful"\|"bold"}` | yes | Offers a game inside the active chat. One open invite/board per match. `tone` is required for Truth or Dare and ignored for Connect 4. |
| `game.accept` | `{"game_id":"uuid"}` | yes | Only the invited guest; starts the board. Connect 4 gives the host the first move; Truth or Dare gives the guest the first choice. |
| `game.decline` | `{"game_id":"uuid"}` | yes | Only the invited guest; closes the invite without touching the chat. |
| `game.move` | `{"game_id":"uuid", "column":0}` | yes | Connect 4 only. Column 0–6. The server owns the board, turn order and win detection. |
| `game.draw` | `{"game_id":"uuid", "mode":"truth"\|"dare"}` | yes | Truth or Dare only. The chooser picks a mode; the server deals three curated cards and moves to `picking`. Repeating it in `picking` swaps the mode and re-deals. |
| `game.choose` | `{"game_id":"uuid", "prompt_id":"uuid"}` or `{"game_id":"uuid", "custom_text":"..."}` | yes | Truth or Dare only. The chooser picks one of the dealt cards or writes a custom prompt (1–180 characters, no links/handles/contact details). Moves to `answering`. |
| `game.done` | `{"game_id":"uuid"}` | yes | Truth or Dare only. The responder answered or performed the prompt. The round closes and the other person chooses next. |
| `game.pass` | `{"game_id":"uuid"}` | yes | Truth or Dare only. The responder passes a round. No penalty; the round closes and the other person chooses next. |
| `game.nudge` | `{"game_id":"uuid"}` | yes | Truth or Dare only. Sends a gentle `game.nudged` event to the other person. Rate-limited to once every 30 s. |
| `game.leave` | `{"game_id":"uuid"}` | yes | Either participant closes the open invite or board. The chat is unaffected. |

### Report categories

`harassment`, `hate`, `sexual`, `spam`, `scam`, `self_harm`, `other`.
`note` is optional, maximum 500 characters.

## 4. Server → client events

| Event | Payload | Notes |
|---|---|---|
| `hello.ack` | `{server_time, session:{display_name,id}, consent_current, active_match?}` | Sent after a valid `hello`. `active_match` is a snapshot when a match survived a disconnect and includes `game?` when a board is still open. If there is no active match but the session is still waiting in the queue, a `queue.joined` event follows. |
| `match.resumed` | `{match_id, partner:{display_name, online, vibe}, context?, started_at, messages:[...], game?}` | Sent right after `hello.ack` when the session had an active match. Messages are the last 50, oldest first. `game` is present when a Connect 4 invite or board is still open. |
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
| `game.started` | `GameView` | The guest accepted. Both people receive the same authoritative state. |
| `game.state` | `GameView` | A move, card, answer, pass or timeout was accepted. Both people receive the new state. |
| `game.nudged` | `{game_id, by_session_id}` | Truth or Dare only. A nudge from the other person; clients ignore their own. |
| `game.result` | `GameView` plus `reason` (`finished`, `declined`, `left`, `timeout`, `expired`, `error`) | The game closed or completed. The conversation continues. |
| `presence.update` | `{online, grace_seconds}` | The stranger lost or regained their socket. |
| `error` | `{code, message, retryable, for_seq?, retry_after_ms?}` | Never closes unless documented. |
| `session.replaced` | `{replaced_by, connection_id}` | Internal pub/sub event. The stale socket closes `4005`. New sockets ignore it. |

### GameView

Common shape for both games (Connect 4 example):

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
  "truth_or_dare": null
}
```

`status` is `invited`, `active`, `won`, `draw`, `declined`, `abandoned` or
`completed` (Truth or Dare only). The client never sends a board, prompt text
for a dealt card, or a winner.

#### Connect 4

`board` is 42 integers, row-major from the bottom row: index `row * 7 + column`,
`0` empty, `1` host, `2` guest. `truth_or_dare` is `null`.

#### Truth or Dare

`board` is `[]`, `winner_session_id` is `null`, and `truth_or_dare` carries the
authoritative round:

```json
{
  "tone": "playful",
  "round": 2,
  "max_rounds": 6,
  "phase": "answering",
  "chooser_session_id": "uuid",
  "responder_session_id": "uuid",
  "mode": "truth",
  "options": [],
  "prompt": {
    "id": "playful-truth-03",
    "mode": "truth",
    "text": "What is a small thing that instantly makes you trust someone?",
    "source": "deck"
  },
  "history": [
    {
      "round": 1,
      "mode": "dare",
      "text": "Tell a joke. If they do not laugh, you owe them a truth.",
      "source": "deck",
      "status": "done",
      "actor_session_id": "uuid"
    }
  ],
  "completed_rounds": 1,
  "passes": 0
}
```

`phase` is `choosing`, `picking`, `answering` or `complete`. Only
`chooser_session_id` may draw or choose; only `responder_session_id` may send
`game.done` or `game.pass`. `options` has three cards while `phase` is `picking`
and is empty otherwise. The deck is curated per tone; custom prompts are
validated by the server and stored in `prompt.text` for reconnect. The round
deadline is `turn_deadline_at`: 3 minutes to choose or pick, 5 minutes to
answer. An expired round is auto-passed by the maintenance sweep so two people
cannot leave a game frozen. A completed game is not ranked and never changes
rating or Spark eligibility.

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
| `GAME_NOT_YOUR_TURN` | no | The other player is to move. |
| `GAME_COLUMN_FULL` | no | That column has no empty cell. |
| `GAME_TIMED_OUT` | no | The turn deadline passed; the board closed. |
| `GAME_EXPIRED` | no | The invite window passed; ask again. |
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

Connect 4 is optional and belongs to one active match. It never becomes a second
chat surface: the board is a modal and the composer stays available underneath.

1. `game.invite` creates one `invited` board per match with a 60-second expiry.
   An existing open board returns `GAME_ALREADY_OPEN`.
2. Only the invited guest can `game.accept` or `game.decline`. Accepting starts
   the board with the host to move; declining closes it silently.
3. `game.move` sends a column, never a board. The server drops the disc, rejects
   a full column, checks win/draw, and flips the turn. A client cannot claim a win.
4. Each turn has `GAME_TURN_SECONDS` (default 120). On expiry the board is
   abandoned with `reason:"timeout"`; the conversation is untouched.
5. Any participant can `game.leave`. A finished, declined or abandoned board can
   be replaced by a fresh invite. A new match always starts without a board.
6. Ending the match abandons an open board. A reconnect restores an open board in
   `hello.ack.active_match.game` and `match.resumed.game`; expired boards are
   closed instead of restored.
7. Games are unranked, unrated and never create a Spark or connection.

## 10. Deliberate limitations

- Typing is ephemeral and never stored.
- Messages are text only; no photos, files or links previews in v1.
- Presence is best-effort (Redis TTL). "Online" means "a socket heartbeat was
  seen recently", not a promise of attention.
- A Redis restart empties the queue. Durable match and message history stay in
  PostgreSQL, so a restarted queue never corrupts an active conversation.
