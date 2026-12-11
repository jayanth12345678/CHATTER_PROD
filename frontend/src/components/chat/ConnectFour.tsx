import { Gamepad2, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import type { GameResultPayload, GameView } from "../../lib/types";
import { Modal } from "../Modal";

const ROWS = 6;
const COLS = 7;

function columnOpen(board: number[], column: number): boolean {
  return (board[(ROWS - 1) * COLS + column] ?? 0) === 0;
}

/** Display-only win highlight. The server result is still the authority. */
function winningCells(board: number[]): Set<number> {
  const directions = [
    [0, 1],
    [1, 0],
    [1, 1],
    [1, -1],
  ];
  for (let row = 0; row < ROWS; row += 1) {
    for (let column = 0; column < COLS; column += 1) {
      const player = board[row * COLS + column];
      if (!player) continue;
      for (const [dr, dc] of directions) {
        const endRow = row + dr * 3;
        const endColumn = column + dc * 3;
        if (endRow < 0 || endRow >= ROWS || endColumn < 0 || endColumn >= COLS) {
          continue;
        }
        const line = [0, 1, 2, 3].map(
          (step) => (row + dr * step) * COLS + column + dc * step,
        );
        if (line.every((index) => board[index] === player)) return new Set(line);
      }
    }
  }
  return new Set();
}

function TurnClock({ deadline }: { deadline: string | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    setNow(Date.now());
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);
  if (!deadline) return null;
  const left = Math.max(0, Math.ceil((new Date(deadline).getTime() - now) / 1000));
  return (
    <span className="game-clock mono">
      {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
    </span>
  );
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
      : `${partnerName} invited you to Connect 4.`;
  }
  if (game.turn_session_id === selfId) return "Your turn.";
  return `${partnerName}'s turn.`;
}

export function GameInviteBar({
  game,
  selfId,
  partnerName,
  onAccept,
  onDecline,
  onLeave,
  onOpen,
}: {
  game: GameView | null;
  selfId: string | null;
  partnerName: string;
  onAccept: (gameId: string) => void;
  onDecline: (gameId: string) => void;
  onLeave: (gameId: string) => void;
  onOpen: () => void;
}) {
  if (!game) return null;
  if (game.status === "invited") {
    const mine = game.host_session_id === selfId;
    return (
      <div className="game-invite" role="status">
        <Gamepad2 size={15} aria-hidden />
        <span className="game-invite-copy">
          {mine ? (
            <>
              Connect 4 invite sent. Waiting for{" "}
              <strong>{partnerName}</strong>.
            </>
          ) : (
            <>
              <strong>{partnerName}</strong> invited you to Connect 4.
            </>
          )}
        </span>
        <span className="game-invite-actions">
          {mine ? (
            <button
              type="button"
              className="text-button"
              onClick={() => onLeave(game.game_id)}
            >
              Cancel
            </button>
          ) : (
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
          )}
        </span>
      </div>
    );
  }
  if (game.status !== "active") return null;
  return (
    <div className="game-invite is-active" role="status">
      <Gamepad2 size={15} aria-hidden />
      <span className="game-invite-copy">
        Connect 4 ·{" "}
        {game.turn_session_id === selfId ? "your turn" : `${partnerName}'s turn`}
      </span>
      <span className="game-invite-actions">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onOpen}>
          Open board
        </button>
      </span>
    </div>
  );
}

export function ConnectFourDialog({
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
  onMove: (gameId: string, column: number) => void;
  onAccept: (gameId: string) => void;
  onDecline: (gameId: string) => void;
  onLeave: (gameId: string) => void;
  onInvite: () => void;
  onClose: () => void;
}) {
  if (!open || !game) return null;
  const isHost = game.host_session_id === selfId;
  const myValue = isHost ? 1 : 2;
  const myTurn = game.status === "active" && game.turn_session_id === selfId;
  const board = game.board.length === ROWS * COLS ? game.board : [];
  const win = winningCells(board);
  const finished =
    game.status === "won" ||
    game.status === "draw" ||
    game.status === "abandoned" ||
    game.status === "declined";

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`Connect 4 with ${partnerName}`}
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
      <div className="connect4-body">
        <div className="connect4-status">
          <strong>{headline(game, result, selfId, partnerName)}</strong>
          {game.status === "active" ? (
            <TurnClock deadline={game.turn_deadline_at} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <div
          className="connect4"
          role="grid"
          aria-label={`Connect 4 board. ${game.moves} moves played.`}
        >
          {Array.from({ length: ROWS }, (_, displayRow) => {
            const row = ROWS - 1 - displayRow;
            return Array.from({ length: COLS }, (_, column) => {
              const index = row * COLS + column;
              const value = board[index] ?? 0;
              const open = columnOpen(board, column);
              return (
                <button
                  key={index}
                  type="button"
                  className={`connect4-cell${value ? " is-filled" : ""}${
                    value === myValue ? " is-you" : value ? " is-them" : ""
                  }${win.has(index) ? " is-winning" : ""}`}
                  onClick={() => onMove(game.game_id, column)}
                  disabled={!myTurn || !open}
                  aria-label={`Column ${column + 1}${
                    value === myValue
                      ? ", your disc"
                      : value
                        ? `, ${partnerName}'s disc`
                        : ""
                  }`}
                />
              );
            });
          })}
        </div>

        <p className="connect4-legend mono">
          Drop a disc. Four in a row wins. Boards close with the conversation.
        </p>
      </div>
    </Modal>
  );
}
