import {
  Flag,
  Flame,
  Gamepad2,
  Heart,
  HelpCircle,
  Layers2,
  ListChecks,
  Paintbrush,
  Pencil,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { GameNudge, GameView, TodMode } from "../../lib/types";
import { NudgeButton, todToneLabel } from "./TruthOrDare";
import { GameClock } from "./GameClock";
import { nhieResultLabel, nhieToneLabel } from "./NeverHaveIEver";
import { unoModeLabel } from "./Uno";

function modeIcon(mode: TodMode) {
  return mode === "truth" ? (
    <HelpCircle size={12} aria-hidden />
  ) : (
    <Flame size={12} aria-hidden />
  );
}

/**
 * The quiet, always-available game strip above the messages. Truth or Dare
 * never takes over the chat: the panel holds the vote, the prompt and the
 * answer, while this strip keeps the current turn and an end button one tap
 * away. Connect 4 and Tic Tac Toe keep their existing board summary; a finished
 * Tic Tac Toe board stays one tap away without reopening over the chat.
 */
export function GameBar({
  game,
  selfId,
  partnerName,
  nudge,
  error,
  onAccept,
  onDecline,
  onLeave,
  onOpen,
  onNudge,
}: {
  game: GameView | null;
  selfId: string | null;
  partnerName: string;
  nudge: GameNudge | null;
  error: string | null;
  onAccept: (gameId: string) => void;
  onDecline: (gameId: string) => void;
  onLeave: (gameId: string) => void;
  onOpen: () => void;
  onNudge: (gameId: string) => void;
}) {
  const [pending, setPending] = useState<string | null>(null);
  const tod = game?.game === "truth_or_dare" ? game.truth_or_dare ?? null : null;
  const rgf =
    game?.game === "red_green_flag" ? game.red_green_flag ?? null : null;
  const tl = game?.game === "two_lies" ? game.two_lies ?? null : null;
  const nhie =
    game?.game === "never_have_i_ever" ? game.never_have_i_ever ?? null : null;
  const doodle =
    game?.game === "guess_the_drawing"
      ? game.guess_the_drawing ?? null
      : null;
  const uno = game?.game === "uno" ? game.uno ?? null : null;
  const ttt = game?.game === "tic_tac_toe" ? game : null;

  useEffect(() => {
    setPending(null);
  }, [
    game?.game_id,
    game?.status,
    game?.moves,
    tod?.phase,
    tod?.round,
    tod?.round_mode,
    rgf?.phase,
    rgf?.round,
    tl?.phase,
    tl?.round,
    nhie?.phase,
    nhie?.round,
    doodle?.phase,
    doodle?.round,
    uno?.phase,
    uno?.turn_session_id,
    uno?.hand_count,
    uno?.top_card?.id,
    error,
  ]);

  if (!game) return null;

  const isMine = game.host_session_id === selfId;
  const title = uno
    ? "UNO"
    : tod
      ? "Truth or Dare"
      : rgf
        ? "Red Flag / Green Flag"
        : tl
          ? "One Truth, Two Lies"
          : nhie
            ? "Never Have I Ever"
            : doodle
              ? "Guess the Drawing"
              : ttt
                ? "Tic Tac Toe"
                : "Connect 4";
  const tone = tod
    ? todToneLabel(tod.tone)
    : nhie
      ? nhieToneLabel(nhie.tone)
      : null;
  const receivedNudge =
    nudge?.gameId === game.game_id && nudge.bySessionId !== selfId;
  const errorLine = error ? (
    <span className="game-bar-error" role="alert">
      {error}
    </span>
  ) : null;

  const act = (label: string, action: () => boolean | void) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    // A closed socket returns false. Release the button instead of spinning.
    if (sent === false) setPending(null);
    return sent;
  };

  if (tod && (game.status === "completed" || tod.phase === "complete")) {
    // Closing the recap used to remove the only route back to it. Keep one
    // quiet strip so the shared history stays reviewable until a new game.
    const answered = tod.completed_rounds;
    const passed = tod.passes;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Sparkles size={15} aria-hidden />
        <span className="game-invite-copy">
          Truth or Dare · {answered} of {tod.max_rounds} answered
          {passed > 0 ? ` · ${passed} passed` : " · no passes"}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View recap
          </button>
        </span>
      </div>
    );
  }

  if (rgf && (game.status === "completed" || rgf.phase === "complete")) {
    const percentage =
      rgf.match_percentage === null ? null : `${rgf.match_percentage}% match`;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Flag size={15} aria-hidden />
        <span className="game-invite-copy">
          Red Flag / Green Flag ·{" "}
          {percentage ??
            `${rgf.matched_rounds} of ${rgf.counted_rounds} matched`}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View recap
          </button>
        </span>
      </div>
    );
  }

  if (tl && (game.status === "completed" || tl.phase === "complete")) {
    const mine = isMine ? tl.host_score : tl.guest_score;
    const theirs = isMine ? tl.guest_score : tl.host_score;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <ListChecks size={15} aria-hidden />
        <span className="game-invite-copy">
          One Truth, Two Lies · you {mine} · <strong>{partnerName}</strong>{" "}
          {theirs} of {tl.max_rounds}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View recap
          </button>
        </span>
      </div>
    );
  }

  if (nhie && (game.status === "completed" || nhie.phase === "complete")) {
    const revealed = nhie.history.filter(
      (entry) => entry.result !== "missed",
    ).length;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Heart size={15} aria-hidden />
        <span className="game-invite-copy">
          Never Have I Ever · {revealed} of {nhie.max_rounds} revealed
          {nhie.missed_rounds > 0 ? ` · ${nhie.missed_rounds} missed` : ""}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View recap
          </button>
        </span>
      </div>
    );
  }

  if (ttt && (game.status === "won" || game.status === "draw")) {
    const headline =
      game.status === "draw"
        ? "a draw"
        : game.winner_session_id === selfId
          ? "you won"
          : `${partnerName} won`;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Pencil size={15} aria-hidden />
        <span className="game-invite-copy">
          Tic Tac Toe · {headline} · {game.moves}{" "}
          {game.moves === 1 ? "mark" : "marks"}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View board
          </button>
        </span>
      </div>
    );
  }

  if (doodle && (game.status === "won" || game.status === "draw")) {
    const mine = isMine ? doodle.host_score : doodle.guest_score;
    const theirs = isMine ? doodle.guest_score : doodle.host_score;
    const headline =
      mine === theirs ? "a draw" : mine > theirs ? "you won" : `${partnerName} won`;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Paintbrush size={15} aria-hidden />
        <span className="game-invite-copy">
          Guess the Drawing · {headline} · you {mine} ·{" "}
          <strong>{partnerName}</strong> {theirs}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View results
          </button>
        </span>
      </div>
    );
  }

  if (
    uno &&
    (uno.phase === "complete" ||
      game.status === "won" ||
      game.status === "abandoned")
  ) {
    const opponentId =
      game.host_session_id === selfId
        ? game.guest_session_id
        : game.host_session_id;
    const mine = selfId ? uno.cards_left[selfId] ?? 0 : 0;
    const theirs = uno.cards_left[opponentId] ?? 0;
    const headline =
      uno.winner_session_id === null
        ? uno.end_reason === "timeout"
          ? "timed out"
          : "table closed"
        : uno.winner_session_id === selfId
          ? "you won"
          : `${partnerName} won`;
    return (
      <div className="game-invite is-active is-complete" role="status">
        <Layers2 size={15} aria-hidden />
        <span className="game-invite-copy">
          UNO · {headline} · {unoModeLabel(uno.mode)} · you {mine} ·{" "}
          <strong>{partnerName}</strong> {theirs}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            View recap
          </button>
        </span>
      </div>
    );
  }

  if (game.status === "invited") {
    return (
      <div className="game-invite" role="status">
        {uno ? (
          <Layers2 size={15} aria-hidden />
        ) : tod ? (
          <Sparkles size={15} aria-hidden />
        ) : rgf ? (
          <Flag size={15} aria-hidden />
        ) : tl ? (
          <ListChecks size={15} aria-hidden />
        ) : nhie ? (
          <Heart size={15} aria-hidden />
        ) : doodle ? (
          <Paintbrush size={15} aria-hidden />
        ) : ttt ? (
          <Pencil size={15} aria-hidden />
        ) : (
          <Gamepad2 size={15} aria-hidden />
        )}
        <span className="game-invite-copy">
          {isMine ? (
            <>
              {title}
              {tone ? ` · ${tone}` : ""} invite sent. Waiting for{" "}
              <strong>{partnerName}</strong>.
            </>
          ) : (
            <>
              <strong>{partnerName}</strong> invited you to {title}
              {tone ? ` · ${tone}` : ""}.
            </>
          )}
        </span>
        <span className="game-invite-actions">
          {isMine ? (
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              Cancel
            </button>
          ) : (
            <>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={Boolean(pending)}
                onClick={() => act("decline", () => onDecline(game.game_id))}
              >
                Not now
              </button>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={Boolean(pending)}
                onClick={() => act("accept", () => onAccept(game.game_id))}
              >
                Accept
              </button>
            </>
          )}
        </span>
        {errorLine}
      </div>
    );
  }

  if (game.status !== "active") return null;

  if (doodle) {
    const roundLabel = `Round ${Math.min(doodle.round, doodle.max_rounds)} of ${doodle.max_rounds}`;
    const amArtist = doodle.artist_session_id === selfId;
    const mine = isMine ? doodle.host_score : doodle.guest_score;
    const theirs = isMine ? doodle.guest_score : doodle.host_score;

    if (doodle.phase === "reveal") {
      return (
        <div className="game-invite is-active is-prompt" role="status">
          <Paintbrush size={15} aria-hidden />
          <span className="game-invite-copy">
            <span className="game-bar-kicker">
              {doodle.reveal_reason === "guessed"
                ? "They got it"
                : doodle.reveal_reason === "skipped"
                  ? "The artist gave up"
                  : "Nobody got it"}{" "}
              · {roundLabel}
              <span className="game-bar-nudge">
                {" "}
                · <GameClock deadline={game.turn_deadline_at} urgentBelow={3} />
              </span>
            </span>
            <span className="game-bar-prompt">
              The word was “{doodle.word ?? "—"}” · you {mine} ·{" "}
              <strong>{partnerName}</strong> {theirs}
            </span>
          </span>
          <span className="game-invite-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
              See the reveal
            </button>
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    return (
      <div className="game-invite is-active is-prompt" role="status">
        <Paintbrush size={15} aria-hidden />
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {amArtist
              ? "Your turn to draw"
              : `${partnerName} is drawing`} · {roundLabel}
            <span className="game-bar-nudge">
              {" "}
              · <GameClock deadline={game.turn_deadline_at} urgentBelow={10} />
            </span>
          </span>
          <span className="game-bar-prompt">
            {amArtist
              ? "Open the canvas and sketch the secret word."
              : "Open the canvas, watch the lines and guess the word."}
          </span>
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-primary btn-sm" onClick={onOpen}>
            {amArtist ? "Open canvas" : "Guess now"}
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (uno) {
    const myTurn = uno.turn_session_id === selfId;
    if (uno.phase === "mode_vote") {
      const myVote =
        uno.votes.find((vote) => vote.session_id === selfId)?.mode ?? null;
      return (
        <div className="game-invite is-active" role="status">
          <Layers2 size={15} aria-hidden />
          <span className="game-invite-copy">
            UNO · mode vote ·{" "}
            {myVote
              ? `you picked ${unoModeLabel(myVote)}`
              : "pick Basic or Stacking"}
            <span className="game-bar-nudge">
              {" "}
              · <GameClock deadline={game.turn_deadline_at} urgentBelow={5} />
            </span>
          </span>
          <span className="game-invite-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              Vote now
            </button>
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    return (
      <div
        className={`game-invite is-active is-prompt${myTurn ? "" : " is-waiting"}`}
        role="status"
      >
        <Layers2 size={15} aria-hidden />
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {myTurn ? "Your turn" : `${partnerName}'s turn`} ·{" "}
            {unoModeLabel(uno.mode)}
            <span className="game-bar-nudge">
              {" "}
              · <GameClock deadline={game.turn_deadline_at} urgentBelow={10} />
            </span>
          </span>
          <span className="game-bar-prompt">
            {uno.pending_draw > 0 ? `+${uno.pending_draw} on the pile · ` : ""}
            your hand {uno.hand_count} · <strong>{partnerName}</strong>{" "}
            {uno.opponent_hand_count}
            {uno.hand_count === 1 ? " · UNO" : ""}
          </span>
        </span>
        <span className="game-invite-actions">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onOpen}
          >
            {myTurn ? "Open table" : "View table"}
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (!tod && !rgf && !tl && !nhie) {
    return (
      <div className="game-invite is-active" role="status">
        {ttt ? (
          <Pencil size={15} aria-hidden />
        ) : (
          <Gamepad2 size={15} aria-hidden />
        )}
        <span className="game-invite-copy">
          {ttt ? "Tic Tac Toe" : "Connect 4"} ·{" "}
          {game.turn_session_id === selfId
            ? ttt
              ? "your turn to draw"
              : "your turn"
            : `${partnerName}'s turn`}
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            Open board
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            Leave
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (rgf) {
    const roundLabel = `Statement ${Math.min(rgf.round, rgf.max_rounds)} of ${rgf.max_rounds}`;
    const myAnswered = Boolean(
      selfId && rgf.answered_session_ids.includes(selfId),
    );
    const theirAnswered = rgf.answered_session_ids.some(
      (sessionId) => sessionId !== selfId,
    );

    if (rgf.phase === "voting" && rgf.statement) {
      return (
        <div className="game-invite is-active is-prompt" role="status">
          <Flag size={15} aria-hidden />
          <span className="game-invite-copy">
            <span className="game-bar-kicker">
              {myAnswered
                ? "Your answer is locked"
                : theirAnswered
                  ? `${partnerName} is locked in`
                  : "Red flag or green flag?"}{" "}
              · {roundLabel}
            </span>
            <span className="game-bar-prompt">
              “{rgf.statement.text}”
              <span className="game-bar-nudge">
                {" "}
                · <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
              </span>
            </span>
          </span>
          <span className="game-invite-actions">
            {myAnswered ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={onOpen}
              >
                View panel
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={onOpen}
              >
                Answer in panel
              </button>
            )}
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    return (
      <div className="game-invite is-active" role="status">
        <Flag size={15} aria-hidden />
        <span className="game-invite-copy">
          Red Flag / Green Flag · {roundLabel} · next statement loading
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            Open game
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (tl) {
    const roundLabel = `Round ${Math.min(tl.round, tl.max_rounds)} of ${tl.max_rounds}`;
    const mySubmitted = Boolean(
      selfId && tl.submitted_session_ids.includes(selfId),
    );
    const theirSubmitted = tl.submitted_session_ids.some(
      (sessionId) => sessionId !== selfId,
    );
    const myGuessed = Boolean(selfId && tl.guessed_session_ids.includes(selfId));
    const mine = isMine ? tl.host_score : tl.guest_score;
    const theirs = isMine ? tl.guest_score : tl.host_score;

    if (tl.phase === "writing") {
      return (
        <div className="game-invite is-active" role="status">
          <ListChecks size={15} aria-hidden />
          <span className="game-invite-copy">
            <span className="game-bar-kicker">
              {mySubmitted
                ? "Your three are in"
                : theirSubmitted
                  ? `${partnerName} is in · your turn to write`
                  : "One truth, two lies"}{" "}
              · {roundLabel}
              <span className="game-bar-nudge">
                {" "}
                · <GameClock deadline={game.turn_deadline_at} urgentBelow={15} />
              </span>
            </span>
            <span className="game-bar-prompt">
              {mySubmitted
                ? `Waiting for ${partnerName}'s three.`
                : tl.topic
                  ? `Write three things about ${tl.topic.text}.`
                  : "Write three short statements."}
            </span>
          </span>
          <span className="game-invite-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              {mySubmitted ? "View your three" : "Write three"}
            </button>
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    if (tl.phase === "guessing") {
      return (
        <div className="game-invite is-active is-prompt" role="status">
          <ListChecks size={15} aria-hidden />
          <span className="game-invite-copy">
            <span className="game-bar-kicker">
              {myGuessed
                ? "Your guess is locked"
                : `One of ${partnerName}'s three is true`}{" "}
              · {roundLabel}
              <span className="game-bar-nudge">
                {" "}
                · <GameClock deadline={game.turn_deadline_at} urgentBelow={8} />
              </span>
            </span>
            <span className="game-bar-prompt">
              {myGuessed
                ? "Waiting for their guess."
                : "Pick the one you think is true. One guess only."}
            </span>
          </span>
          <span className="game-invite-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              {myGuessed ? "View the round" : "Guess in panel"}
            </button>
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    return (
      <div className="game-invite is-active" role="status">
        <ListChecks size={15} aria-hidden />
        <span className="game-invite-copy">
          One Truth, Two Lies · {roundLabel} · you {mine} ·{" "}
          <strong>{partnerName}</strong> {theirs}
          <span className="game-bar-nudge">
            {" "}
            · <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
          </span>
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            See the reveal
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (nhie) {
    const roundLabel = `Prompt ${Math.min(nhie.round, nhie.max_rounds)} of ${nhie.max_rounds}`;
    const myLocked = Boolean(
      selfId && nhie.answered_session_ids.includes(selfId),
    );
    const theirLocked = nhie.answered_session_ids.some(
      (sessionId) => sessionId !== selfId,
    );

    if (nhie.phase === "answering" && nhie.prompt) {
      return (
        <div className="game-invite is-active is-prompt" role="status">
          <Heart size={15} aria-hidden />
          <span className="game-invite-copy">
            <span className="game-bar-kicker">
              {myLocked
                ? "Your answer is locked"
                : theirLocked
                  ? `${partnerName} is locked in`
                  : "Never have I ever"} · {roundLabel}
              <span className="game-bar-nudge">
                {" "}
                · <GameClock deadline={game.turn_deadline_at} urgentBelow={5} />
              </span>
            </span>
            <span className="game-bar-prompt">
              “{nhie.prompt.text}”
            </span>
          </span>
          <span className="game-invite-actions">
            {myLocked ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={onOpen}
              >
                View panel
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={onOpen}
              >
                Answer in panel
              </button>
            )}
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => act("leave", () => onLeave(game.game_id))}
            >
              End
            </button>
          </span>
          {errorLine}
        </div>
      );
    }

    return (
      <div className="game-invite is-active is-prompt" role="status">
        <Heart size={15} aria-hidden />
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            The reveal · {nhieResultLabel(nhie.result)} · {roundLabel}
            <span className="game-bar-nudge">
              {" "}
              · <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
            </span>
          </span>
          <span className="game-bar-prompt">
            Both answers are in. Open the panel to see them together.
          </span>
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
            See the reveal
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (!tod) return null;

  const isGiver = tod.giver_session_id === selfId;
  const isTaker = tod.taker_session_id === selfId;
  const roundLabel = `Round ${Math.min(tod.round, tod.max_rounds)} of ${tod.max_rounds}`;
  const nudgeNote = receivedNudge ? (
    <span className="game-bar-nudge"> · nudged you</span>
  ) : null;

  if (tod.phase === "mode_vote") {
    const myVote = tod.votes.find((vote) => vote.session_id === selfId)?.format;
    return (
      <div className="game-invite is-active" role="status">
        <Sparkles size={15} aria-hidden />
        <span className="game-invite-copy">
          Truth or Dare · format vote ·{" "}
          {myVote ? "your vote is in" : "pick curated or custom"}
          <span className="game-bar-nudge">
            {" "}
            · <GameClock deadline={game.turn_deadline_at} urgentBelow={5} />
          </span>
        </span>
        <span className="game-invite-actions">
          <button type="button" className="btn btn-primary btn-sm" onClick={onOpen}>
            Vote now
          </button>
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (tod.phase === "choosing") {
    return (
      <div className="game-invite is-active" role="status">
        <Sparkles size={15} aria-hidden />
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {isTaker ? "Your turn to choose" : `${partnerName} is choosing`} ·{" "}
            {roundLabel}
            {nudgeNote}
          </span>
          <span className="game-bar-prompt">
            {isTaker
              ? "Truth or dare? Pick one inside the panel."
              : "Truth or dare is up to them. The prompt comes next."}
          </span>
        </span>
        <span className="game-invite-actions">
          {isTaker ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              Choose truth or dare
            </button>
          ) : (
            <NudgeButton
              partnerName={partnerName}
              disabled={Boolean(pending)}
              onNudge={() => onNudge(game.game_id)}
            />
          )}
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (tod.phase === "giving" && tod.round_mode) {
    return (
      <div
        className={`game-invite is-active is-prompt${isGiver ? "" : " is-waiting"}`}
        role="status"
      >
        {modeIcon(tod.round_mode)}
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {isGiver
              ? "Your turn to give"
              : `${partnerName} is preparing your ${tod.round_mode}`}{" "}
            · {roundLabel}
            {nudgeNote}
          </span>
          <span className={`game-bar-prompt is-${tod.round_mode}`}>
            <span className="game-bar-mode">
              {modeIcon(tod.round_mode)}
              {tod.round_mode}
            </span>
            {isGiver
              ? tod.format === "curated"
                ? "Pick one of three cards inside the panel."
                : `Write a short ${tod.round_mode} for ${partnerName}.`
              : "It lands here, not in the chat."}
          </span>
        </span>
        <span className="game-invite-actions">
          {isGiver ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              Give prompt
            </button>
          ) : (
            <NudgeButton
              partnerName={partnerName}
              disabled={Boolean(pending)}
              onNudge={() => onNudge(game.game_id)}
            />
          )}
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  if (tod.phase === "answering" && tod.prompt) {
    return (
      <div
        className={`game-invite is-active is-prompt${isTaker ? "" : " is-waiting"}`}
        role="status"
      >
        {modeIcon(tod.prompt.mode)}
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {isTaker ? "Your turn to answer" : `${partnerName} is answering`} ·{" "}
            {roundLabel}
            {nudgeNote}
          </span>
          <span className={`game-bar-prompt is-${tod.prompt.mode}`}>
            <span className="game-bar-mode">
              {modeIcon(tod.prompt.mode)}
              {tod.prompt.mode}
            </span>
            “{tod.prompt.text}”
          </span>
        </span>
        <span className="game-invite-actions">
          {isTaker ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onOpen}
            >
              Answer in panel
            </button>
          ) : (
            <NudgeButton
              partnerName={partnerName}
              disabled={Boolean(pending)}
              onNudge={() => onNudge(game.game_id)}
            />
          )}
          <button
            type="button"
            className="text-button"
            disabled={Boolean(pending)}
            onClick={() => act("leave", () => onLeave(game.game_id))}
          >
            End
          </button>
        </span>
        {errorLine}
      </div>
    );
  }

  return (
    <div className="game-invite is-active" role="status">
      <Sparkles size={15} aria-hidden />
      <span className="game-invite-copy">
        Truth or Dare · {tone} · {roundLabel} ·{" "}
        {isGiver ? "your turn to give" : isTaker ? "your move" : "waiting"}
        {nudgeNote}
      </span>
      <span className="game-invite-actions">
        {isTaker || !isGiver ? (
          <NudgeButton
            partnerName={partnerName}
            disabled={Boolean(pending)}
            onNudge={() => onNudge(game.game_id)}
          />
        ) : null}
        <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
          Open game
        </button>
        <button
          type="button"
          className="text-button"
          disabled={Boolean(pending)}
          onClick={() => act("leave", () => onLeave(game.game_id))}
        >
          End
        </button>
      </span>
      {errorLine}
    </div>
  );
}
