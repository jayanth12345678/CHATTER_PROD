import { RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import type { GameResultPayload, GameView } from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const CELLS = 9;
const WIN_LINES: ReadonlyArray<readonly [number, number, number]> = [
  [0, 1, 2],
  [3, 4, 5],
  [6, 7, 8],
  [0, 3, 6],
  [1, 4, 7],
  [2, 5, 8],
  [0, 4, 8],
  [2, 4, 6],
];

type MarkKind = "x" | "o";

function markFor(value: number): MarkKind | null {
  if (value === 1) return "x";
  if (value === 2) return "o";
  return null;
}

/** Display-only highlight. The server result remains the authority. */
function winningLine(board: number[]): readonly [number, number, number] | null {
  if (board.length !== CELLS) return null;
  for (const line of WIN_LINES) {
    const [first, middle, last] = line;
    const value = board[first];
    if (value && board[middle] === value && board[last] === value) return line;
  }
  return null;
}

function cellCenter(index: number) {
  return {
    x: (index % 3) * (100 / 3) + 100 / 6,
    y: Math.floor(index / 3) * (100 / 3) + 100 / 6,
  };
}

function winStroke(line: readonly [number, number, number]): string {
  const start = cellCenter(line[0]);
  const end = cellCenter(line[2]);
  return `M ${start.x} ${start.y} Q ${(start.x + end.x) / 2 + 1.8} ${
    (start.y + end.y) / 2 - 1.6
  } ${end.x} ${end.y}`;
}

function headline(
  game: GameView,
  result: GameResultPayload | null,
  selfId: string | null,
  partnerName: string,
): string {
  if (game.status === "won") {
    return game.winner_session_id === selfId
      ? "You won."
      : `${partnerName} won.`;
  }
  if (game.status === "draw") return "A draw.";
  if (game.status === "declined") return `${partnerName} passed on the game.`;
  if (game.status === "abandoned") {
    switch (result?.reason) {
      case "left":
        return "The board closed.";
      case "timeout":
        return "The board timed out.";
      case "expired":
        return "The invite expired.";
      case "error":
        return "The board hit a problem and closed.";
      default:
        return "Game over.";
    }
  }
  if (game.status === "invited") {
    return game.host_session_id === selfId
      ? `Waiting for ${partnerName} to accept.`
      : `${partnerName} invited you to Tic Tac Toe.`;
  }
  if (game.turn_session_id === selfId) {
    return "Your turn. Draw your mark.";
  }
  return `${partnerName} is taking their turn.`;
}

function MarkGlyph({
  kind,
  ghost = false,
  winning = false,
  pending = false,
}: {
  kind: MarkKind;
  ghost?: boolean;
  winning?: boolean;
  pending?: boolean;
}) {
  return (
    <svg
      className={`ttt-mark ttt-mark-${kind}${ghost ? " is-ghost" : ""}${
        winning ? " is-winning" : ""
      }${pending ? " is-pending" : ""}`}
      viewBox="0 0 100 100"
      aria-hidden
      focusable="false"
    >
      {kind === "x" ? (
        <>
          <path
            pathLength={1}
            d="M 22 20 C 32 31, 44 46, 57 59 C 65 67, 72 75, 79 81"
          />
          <path
            pathLength={1}
            d="M 79 20 C 69 31, 57 45, 47 57 C 38 67, 29 75, 21 80"
          />
        </>
      ) : (
        <path
          pathLength={1}
          d="M 49 17 C 65 14, 82 27, 84 45 C 86 66, 69 84, 49 84 C 28 84, 14 68, 16 47 C 18 27, 35 15, 53 17 C 60 18, 67 21, 72 26"
        />
      )}
    </svg>
  );
}

export function TicTacToeDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  onMove,
  onAccept,
  onDecline,
  onLeave,
  onInvite,
  onClose,
}: {
  open: boolean;
  game: GameView | null;
  result: GameResultPayload | null;
  selfId: string | null;
  partnerName: string;
  error: string | null;
  onMove: (gameId: string, cell: number) => boolean;
  onAccept: (gameId: string) => void;
  onDecline: (gameId: string) => void;
  onLeave: (gameId: string) => void;
  onInvite: () => void;
  onClose: () => void;
}) {
  const [pendingCell, setPendingCell] = useState<number | null>(null);

  useEffect(() => {
    // The server is the only writer of the board. A pending pencil stroke is
    // dropped as soon as the authoritative frame arrives, or when the error
    // proves the move was rejected.
    setPendingCell(null);
  }, [
    game?.game_id,
    game?.status,
    game?.turn_session_id,
    game?.moves,
    error,
  ]);

  if (!open || !game) return null;

  const isHost = game.host_session_id === selfId;
  const myValue = isHost ? 1 : 2;
  const myMark: MarkKind = isHost ? "x" : "o";
  const theirMark: MarkKind = isHost ? "o" : "x";
  const myTurn = game.status === "active" && game.turn_session_id === selfId;
  const board = game.board.length === CELLS ? game.board : [];
  const line = game.status === "won" ? winningLine(board) : null;
  const finished =
    game.status === "won" ||
    game.status === "draw" ||
    game.status === "abandoned" ||
    game.status === "declined";

  const place = (cell: number) => {
    if (!myTurn || pendingCell !== null || board[cell]) return;
    const sent = onMove(game.game_id, cell);
    if (sent) setPendingCell(cell);
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`Tic Tac Toe with ${partnerName}`}
      footer={
        <>
          <span className="modal-foot-note">
            Optional and unranked. The chat keeps going either way.
          </span>
          {finished ? (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onInvite}
            >
              <RotateCcw size={14} aria-hidden />
              Play again
            </button>
          ) : game.status === "invited" && !isHost ? (
            <>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => onDecline(game.game_id)}
              >
                Not now
              </button>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onAccept(game.game_id)}
              >
                Accept
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => onLeave(game.game_id)}
            >
              Leave game
            </button>
          )}
          <button type="button" className="btn btn-sm" onClick={onClose}>
            Close
          </button>
        </>
      }
    >
      <div className={`ttt-body${finished ? " is-finished" : ""}`}>
        <div className="ttt-status">
          <div className="ttt-status-copy">
            <strong>{headline(game, result, selfId, partnerName)}</strong>
            <span>
              {game.status === "invited"
                ? "Nine squares. X draws first."
                : finished
                  ? `${game.moves} ${game.moves === 1 ? "mark" : "marks"} on the board.`
                  : "Three in a row wins."}
            </span>
          </div>
          {game.status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} />
          ) : null}
        </div>

        <div className="ttt-players">
          <span className={`ttt-player${myTurn ? " is-active" : ""}`}>
            <span className="ttt-player-mark" aria-hidden>
              <MarkGlyph kind={myMark} />
            </span>
            <span className="ttt-player-copy">
              <strong>You</strong>
              <span>{myMark.toUpperCase()}</span>
            </span>
          </span>
          <span className="ttt-player-sep" aria-hidden>
            vs
          </span>
          <span className={`ttt-player is-partner${!myTurn && game.status === "active" ? " is-active" : ""}`}>
            <span className="ttt-player-mark" aria-hidden>
              <MarkGlyph kind={theirMark} />
            </span>
            <span className="ttt-player-copy">
              <strong>{partnerName}</strong>
              <span>{theirMark.toUpperCase()}</span>
            </span>
          </span>
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <div className="ttt-board-wrap">
          <div
            className={`ttt-board${myTurn ? " is-live" : ""}`}
            role="group"
            aria-label={`Tic Tac Toe board. ${game.moves} moves played.`}
          >
            <svg
              className="ttt-grid"
              viewBox="0 0 100 100"
              aria-hidden
              focusable="false"
            >
              <path d="M 33.4 3 C 32.9 31, 33.7 67, 33.2 97" />
              <path d="M 66.6 3 C 67.2 34, 66.4 68, 66.8 97" />
              <path d="M 3 33.4 C 31 32.8, 67 33.6, 97 33.1" />
              <path d="M 3 66.6 C 34 67.3, 68 66.4, 97 66.9" />
            </svg>

            {line ? (
              <svg
                className="ttt-win-swipe"
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                aria-hidden
                focusable="false"
              >
                <path pathLength={1} d={winStroke(line)} />
              </svg>
            ) : null}

            <div className="ttt-cells">
              {Array.from({ length: CELLS }, (_, index) => {
                const value = board[index] ?? 0;
                const pending = value === 0 && pendingCell === index;
                const displayed = value || (pending ? myValue : 0);
                const kind = markFor(displayed);
                const row = Math.floor(index / 3) + 1;
                const column = (index % 3) + 1;
                const label = value
                  ? value === myValue
                    ? `Row ${row}, column ${column}, your ${myMark.toUpperCase()}`
                    : `Row ${row}, column ${column}, ${partnerName}'s ${theirMark.toUpperCase()}`
                  : `Row ${row}, column ${column}, empty${
                      myTurn && pendingCell === null ? ", tap to draw" : ""
                    }`;
                return (
                  <button
                    key={index}
                    type="button"
                    className={`ttt-cell${displayed ? " is-filled" : ""}${
                      displayed === myValue ? " is-you" : displayed ? " is-them" : ""
                    }${line?.includes(index) ? " is-winning" : ""}`}
                    onClick={() => place(index)}
                    disabled={!myTurn || pendingCell !== null || Boolean(value)}
                    aria-label={label}
                  >
                    {kind ? (
                      <MarkGlyph
                        kind={kind}
                        winning={Boolean(line?.includes(index))}
                        pending={pending}
                      />
                    ) : null}
                    {!displayed && myTurn ? (
                      <MarkGlyph kind={myMark} ghost />
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <p className="ttt-legend mono">
          Pencil and ink. Three in a row wins. Boards close with the
          conversation.
        </p>
      </div>
    </Modal>
  );
}
