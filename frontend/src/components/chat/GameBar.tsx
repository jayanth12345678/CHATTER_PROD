import {
  Check,
  Flame,
  Gamepad2,
  HelpCircle,
  MessageCircle,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { GameNudge, GameView, TodMode } from "../../lib/types";
import { NudgeButton, todToneLabel } from "./TruthOrDare";

function modeIcon(mode: TodMode) {
  return mode === "truth" ? (
    <HelpCircle size={12} aria-hidden />
  ) : (
    <Flame size={12} aria-hidden />
  );
}

/**
 * The quiet, always-available game strip above the messages. It never replaces
 * the composer: answering still happens in the real chat, and the full panel is
 * only opened on purpose.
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
  onDone,
  onPass,
  onNudge,
  onAnswerInChat,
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
  onDone: (gameId: string) => void;
  onPass: (gameId: string) => void;
  onNudge: (gameId: string) => void;
  onAnswerInChat: () => void;
}) {
  const [pending, setPending] = useState<string | null>(null);
  const tod = game?.game === "truth_or_dare" ? game.truth_or_dare ?? null : null;

  useEffect(() => {
    setPending(null);
  }, [game?.game_id, game?.status, tod?.phase, tod?.round, tod?.options, error]);

  if (!game) return null;

  const isMine = game.host_session_id === selfId;
  const title = tod ? "Truth or Dare" : "Connect 4";
  const tone = tod ? todToneLabel(tod.tone) : null;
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

  if (game.status === "invited") {
    return (
      <div className="game-invite" role="status">
        {tod ? <Sparkles size={15} aria-hidden /> : <Gamepad2 size={15} aria-hidden />}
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

  if (!tod) {
    return (
      <div className="game-invite is-active" role="status">
        <Gamepad2 size={15} aria-hidden />
        <span className="game-invite-copy">
          Connect 4 ·{" "}
          {game.turn_session_id === selfId
            ? "your turn"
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

  const myRole =
    tod.chooser_session_id === selfId
      ? "chooser"
      : tod.responder_session_id === selfId
        ? "responder"
        : null;

  if (tod.phase === "answering" && tod.prompt) {
    const answering = myRole === "responder";
    return (
      <div
        className={`game-invite is-active is-prompt${answering ? "" : " is-waiting"}`}
        role="status"
      >
        {answering ? <MessageCircle size={15} aria-hidden /> : <Sparkles size={15} aria-hidden />}
        <span className="game-invite-copy">
          <span className="game-bar-kicker">
            {answering ? "Your turn" : `${partnerName} is answering`} · Round{" "}
            {Math.min(tod.round, tod.max_rounds)} of {tod.max_rounds}
            {receivedNudge ? <span className="game-bar-nudge"> · nudged you</span> : null}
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
          {answering ? (
            <>
              <button
                type="button"
                className="text-button"
                disabled={Boolean(pending)}
                onClick={() => act("pass", () => onPass(game.game_id))}
              >
                Pass
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={Boolean(pending)}
                onClick={() => act("done", () => onDone(game.game_id))}
              >
                <Check size={13} aria-hidden />
                Done
              </button>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={onAnswerInChat}
              >
                Answer in chat
              </button>
            </>
          ) : (
            <NudgeButton
              partnerName={partnerName}
              disabled={Boolean(pending)}
              onNudge={() => onNudge(game.game_id)}
            />
          )}
        </span>
        {errorLine}
      </div>
    );
  }

  const choosing = tod.phase === "choosing";
  const theirTurn = myRole !== "chooser";
  return (
    <div className="game-invite is-active" role="status">
      <Sparkles size={15} aria-hidden />
      <span className="game-invite-copy">
        Truth or Dare · {tone} ·{" "}
        {theirTurn
          ? `${partnerName} is ${choosing ? "choosing" : "picking"}`
          : `your turn to ${choosing ? "choose" : "pick"}`}
        {receivedNudge ? (
          <span className="game-bar-nudge"> · nudged you</span>
        ) : null}
      </span>
      <span className="game-invite-actions">
        {theirTurn ? (
          <NudgeButton
            partnerName={partnerName}
            disabled={Boolean(pending)}
            onNudge={() => onNudge(game.game_id)}
          />
        ) : null}
        <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
          Open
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
