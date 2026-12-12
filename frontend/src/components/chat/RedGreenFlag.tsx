import {
  Check,
  Clock3,
  Flag,
  Heart,
  Lock,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type {
  GameResultPayload,
  GameView,
  RedGreenFlagView,
  RgfChoice,
  RgfResult,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const RESULT_COPY: Record<RgfResult, { label: string; icon: typeof Check }> = {
  matched: { label: "Same call", icon: Check },
  different: { label: "Split", icon: X },
  missed: { label: "Time ran out", icon: Clock3 },
};

function resultLabel(percentage: number | null): string {
  if (percentage === null) return "No shared answers";
  if (percentage >= 85) return "Same wavelength";
  if (percentage >= 65) return "Mostly in sync";
  if (percentage >= 45) return "A little of both";
  if (percentage >= 25) return "Different instincts";
  return "Opposites attract?";
}

function clampRound(rgf: RedGreenFlagView): number {
  return Math.min(Math.max(rgf.round, 1), rgf.max_rounds);
}

function RgfProgress({ rgf }: { rgf: RedGreenFlagView }) {
  const current = clampRound(rgf);
  return (
    <span
      className="rgf-progress"
      role="img"
      aria-label={`Statement ${current} of ${rgf.max_rounds}`}
    >
      {Array.from({ length: rgf.max_rounds }, (_, index) => {
        const result = rgf.results[index];
        return (
          <i
            key={index}
            className={`rgf-step${result ? ` is-${result}` : ""}${
              rgf.phase !== "complete" && index + 1 === current
                ? " is-current"
                : ""
            }`}
            aria-hidden
          />
        );
      })}
    </span>
  );
}

function RgfWaiting({
  partnerName,
  answered,
}: {
  partnerName: string;
  answered: boolean;
}) {
  return (
    <span className={`rgf-lock${answered ? " is-in" : ""}`}>
      <Lock size={11} aria-hidden />
      {answered ? "Locked in" : `${partnerName} is choosing`}
    </span>
  );
}

/**
 * The reveal is the only score the client ever sees. While a statement is
 * open, both people only know whether the other has locked a choice, never
 * which one. The server sends the running totals as zero until the last
 * statement closes.
 */
export function RedGreenFlagDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  onFlag,
  onResolve,
  onAccept,
  onDecline,
  onLeave,
  onPlayAgain,
  onClose,
}: {
  open: boolean;
  game: GameView | null;
  result: GameResultPayload | null;
  selfId: string | null;
  partnerName: string;
  error: string | null;
  onFlag: (gameId: string, choice: RgfChoice) => boolean;
  onResolve: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onPlayAgain: () => boolean;
  onClose: () => void;
}) {
  const rgf =
    game?.game === "red_green_flag" ? game.red_green_flag ?? null : null;
  const [pending, setPending] = useState<string | null>(null);
  const [picked, setPicked] = useState<{
    statementId: string;
    choice: RgfChoice;
  } | null>(null);
  const resolveRef = useRef(onResolve);

  useEffect(() => {
    resolveRef.current = onResolve;
  }, [onResolve]);

  const statementId = rgf?.statement?.id ?? null;
  const answered = rgf?.answered_session_ids ?? [];

  useEffect(() => {
    setPending(null);
  }, [
    game?.game_id,
    game?.status,
    rgf?.round,
    rgf?.phase,
    statementId,
    answered,
    error,
  ]);

  useEffect(() => {
    setPicked(null);
  }, [game?.game_id, statementId, error]);

  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(() => setPending(null), 8000);
    return () => window.clearTimeout(timer);
  }, [pending]);

  // The sweep is a fallback, not the clock. A single safe nudge at the
  // deadline keeps both clients moving; the server ignores it if early.
  useEffect(() => {
    if (
      !game ||
      game.status !== "active" ||
      rgf?.phase !== "voting" ||
      !game.turn_deadline_at
    ) {
      return;
    }
    const gameId = game.game_id;
    const delay = Math.max(
      0,
      new Date(game.turn_deadline_at).getTime() - Date.now(),
    );
    const timer = window.setTimeout(
      () => resolveRef.current(gameId),
      delay + 250,
    );
    return () => window.clearTimeout(timer);
  }, [game?.game_id, game?.status, game?.turn_deadline_at, rgf?.phase, rgf?.round]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const finished =
    status === "completed" || status === "declined" || status === "abandoned";
  const myAnswered = Boolean(selfId && answered.includes(selfId));
  const theirAnswered = answered.some((id) => id !== selfId);
  const myLocked = myAnswered || Boolean(picked);

  const run = (label: string, action: () => boolean) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    if (!sent) setPending(null);
    return sent;
  };

  let footer: ReactNode;
  if (!rgf) {
    footer = (
      <button type="button" className="btn btn-sm" onClick={onClose}>
        Close
      </button>
    );
  } else if (isInvite) {
    footer = isHost ? (
      <>
        <span className="modal-foot-note">
          Waiting for {partnerName} to accept. They can say no, and the chat
          stays exactly as it is.
        </span>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => run("leave", () => onLeave(game.game_id))}
        >
          Cancel invite
        </button>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </>
    ) : (
      <>
        <span className="modal-foot-note">
          {rgf.max_rounds} statements · 10 seconds each · no score until the end
        </span>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            onDecline(game.game_id);
            onClose();
          }}
        >
          Not now
        </button>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={() => run("accept", () => onAccept(game.game_id))}
        >
          Accept
        </button>
      </>
    );
  } else if (finished) {
    footer = (
      <>
        <span className="modal-foot-note">
          Unranked and optional. Nothing here changes your rating or Spark.
        </span>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={Boolean(pending)}
          onClick={() => run("again", onPlayAgain)}
        >
          <RefreshCw size={14} aria-hidden />
          Play again
        </button>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </>
    );
  } else {
    footer = (
      <>
        <span className="modal-foot-note">
          Report and block stay in the chat menu. Ending the game is always
          allowed.
        </span>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={Boolean(pending)}
          onClick={() => {
            if (onLeave(game.game_id)) onClose();
          }}
        >
          <X size={14} aria-hidden />
          End game
        </button>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </>
    );
  }

  let body: ReactNode = null;

  if (!rgf) {
    body = (
      <p className="tod-empty" role="alert">
        This game state couldn't be read. Close it and start a new game.
      </p>
    );
  } else if (isInvite) {
    body = (
      <div className="rgf-invite-body">
        <div className="rgf-invite-mark" aria-hidden>
          <Flag size={25} />
        </div>
        <h3>{isHost ? "Invite on its way." : "Red flag or green flag?"}</h3>
        <p>
          {isHost
            ? `Once ${partnerName} accepts, you both see the same short statement and get ten seconds to lock a private answer. Your choices stay hidden until the final reveal.`
            : `${partnerName} wants to see how your instincts line up. You both read the same statement and privately call it a red flag or a green flag.`}
        </p>
        <div className="rgf-invite-facts">
          <span>
            <Flag size={13} aria-hidden />
            {rgf.max_rounds} statements
          </span>
          <span>
            <Clock3 size={13} aria-hidden />
            10 seconds each
          </span>
          <span>
            <Lock size={13} aria-hidden />
            Choices stay hidden
          </span>
        </div>
        <p className="rgf-invite-note">
          No free text, photos, or links. A missed statement is skipped, not
          held against either of you.
        </p>
      </div>
    );
  } else if (status === "declined" || status === "abandoned") {
    const closedCopy =
      status === "declined"
        ? `${partnerName} isn't up for this one right now. The chat carries on.`
        : result?.reason === "left"
          ? "The game closed and its statements were erased. The conversation is still here."
          : result?.reason === "timeout"
            ? "The game timed out and its statements were erased. Nothing was lost."
            : result?.reason === "expired"
              ? "The invite expired before anyone accepted."
              : "This game closed. Nothing was kept and the chat is untouched.";
    body = (
      <div className="tod-closed-body">
        <span className="tod-closed-mark" aria-hidden>
          <X size={22} />
        </span>
        <h3>Nothing lost.</h3>
        <p>{closedCopy}</p>
        <p className="tod-closed-foot">
          Game panels close with the conversation and never change your rating
          or Spark.
        </p>
      </div>
    );
  } else if (rgf.phase === "complete" || status === "completed") {
    const percentage = rgf.match_percentage;
    body = (
      <div className="rgf-complete-body">
        <div className="rgf-reveal">
          <span className="rgf-reveal-kicker mono">Your flag match</span>
          <strong className="rgf-percent">
            {percentage === null ? "—" : `${percentage}%`}
          </strong>
          <span className="rgf-reveal-label">{resultLabel(percentage)}</span>
          <p>
            {rgf.counted_rounds === 0
              ? "You didn't both answer the same statement this time. No score, no awkwardness."
              : percentage === null
                ? "There wasn't enough time to compare answers."
                : `You both answered ${rgf.counted_rounds} of ${rgf.max_rounds} statements and matched on ${rgf.matched_rounds}.`}
          </p>
        </div>

        <div className="rgf-recap-grid">
          <span className="rgf-recap-card">
            <strong>{rgf.matched_rounds}</strong>
            <span>matched</span>
          </span>
          <span className="rgf-recap-card">
            <strong>{rgf.counted_rounds - rgf.matched_rounds}</strong>
            <span>split</span>
          </span>
          <span className="rgf-recap-card">
            <strong>{rgf.max_rounds - rgf.counted_rounds}</strong>
            <span>missed</span>
          </span>
        </div>

        {rgf.results.length > 0 ? (
          <div className="rgf-results" aria-label="Statement results">
            {rgf.results.map((item, index) => {
              const copy = RESULT_COPY[item];
              const Icon = copy.icon;
              return (
                <span
                  key={index}
                  className={`rgf-result is-${item}`}
                  title={`Statement ${index + 1}: ${copy.label}`}
                >
                  <Icon size={12} aria-hidden />
                  <span className="mono">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                </span>
              );
            })}
          </div>
        ) : null}

        <p className="rgf-recap-note">
          Statements and private choices were erased when the game ended. Only
          this shared recap remains.
        </p>
      </div>
    );
  } else if (rgf.phase === "voting" && rgf.statement) {
    body = (
      <div className="rgf-play">
        <div className="rgf-meta">
          <span className="rgf-badge">
            <Flag size={13} aria-hidden />
            Red Flag / Green Flag
          </span>
          <span className="rgf-round mono">
            Statement {clampRound(rgf)} / {rgf.max_rounds}
          </span>
          <RgfProgress rgf={rgf} />
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <section className="rgf-phase" aria-live="polite">
          <article className="rgf-card">
            <span className="rgf-card-kicker mono">The statement</span>
            <p>{rgf.statement.text}</p>
            <span className="rgf-card-foot">
              <Lock size={11} aria-hidden />
              Your call stays private until the end.
            </span>
          </article>

          <div className="rgf-choices" role="group" aria-label="Red flag or green flag">
            <button
              type="button"
              className={`rgf-choice is-red${
                picked?.statementId === rgf.statement.id &&
                picked.choice === "red"
                  ? " is-picked"
                  : ""
              }`}
              disabled={Boolean(myAnswered) || Boolean(pending)}
              aria-pressed={
                picked?.statementId === rgf.statement.id &&
                picked.choice === "red"
              }
              onClick={() => {
                if (pending) return;
                const sent = run("red", () => onFlag(game.game_id, "red"));
                if (sent) {
                  setPicked({
                    statementId: rgf.statement!.id,
                    choice: "red",
                  });
                }
              }}
            >
              <span className="rgf-choice-mark" aria-hidden>
                <Flag size={19} />
              </span>
              <span className="rgf-choice-copy">
                <span className="rgf-choice-kicker mono">Dealbreaker</span>
                <strong>Red flag</strong>
              </span>
              <span className="rgf-choice-check" aria-hidden>
                {myLocked && picked?.choice === "red" ? <Check size={14} /> : null}
              </span>
            </button>

            <button
              type="button"
              className={`rgf-choice is-green${
                picked?.statementId === rgf.statement.id &&
                picked.choice === "green"
                  ? " is-picked"
                  : ""
              }`}
              disabled={Boolean(myAnswered) || Boolean(pending)}
              aria-pressed={
                picked?.statementId === rgf.statement.id &&
                picked.choice === "green"
              }
              onClick={() => {
                if (pending) return;
                const sent = run("green", () => onFlag(game.game_id, "green"));
                if (sent) {
                  setPicked({
                    statementId: rgf.statement!.id,
                    choice: "green",
                  });
                }
              }}
            >
              <span className="rgf-choice-mark" aria-hidden>
                <Heart size={19} />
              </span>
              <span className="rgf-choice-copy">
                <span className="rgf-choice-kicker mono">Good sign</span>
                <strong>Green flag</strong>
              </span>
              <span className="rgf-choice-check" aria-hidden>
                {myLocked && picked?.choice === "green" ? (
                  <Check size={14} />
                ) : null}
              </span>
            </button>
          </div>

          <div className="rgf-vote-status" aria-live="polite">
            <span className={myLocked ? "is-in" : ""}>
              <Lock size={12} aria-hidden />
              You: {myLocked ? "locked in" : "pick one"}
            </span>
            <RgfWaiting partnerName={partnerName} answered={theirAnswered} />
          </div>

          <p className="rgf-footnote">
            <ShieldCheck size={12} aria-hidden />
            There is no wrong answer. Your choice is final for this statement
            and never appears in the chat.
          </p>
        </section>
      </div>
    );
  } else {
    body = (
      <div className="rgf-play rgf-waiting-body">
        <div className="rgf-meta">
          <span className="rgf-badge">
            <Flag size={13} aria-hidden />
            Red Flag / Green Flag
          </span>
          <span className="rgf-round mono">
            Statement {clampRound(rgf)} / {rgf.max_rounds}
          </span>
        </div>
        <div className="rgf-phase rgf-phase-wait" role="status">
          <Sparkles size={22} aria-hidden />
          <h3>Next statement is on its way.</h3>
          <p>
            The last one closed. The next short statement will appear here for
            both of you at the same time.
          </p>
        </div>
      </div>
    );
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`Red Flag / Green Flag with ${partnerName}`}
      footer={footer}
    >
      {body}
    </Modal>
  );
}
