import {
  ArrowRight,
  Check,
  Clock3,
  Flame,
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
  NhieAnswer,
  NhieResult,
  NeverHaveIEverView,
  TodTone,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const TONES: {
  id: TodTone;
  label: string;
  hint: string;
  promise: string;
  icon: typeof Heart;
}[] = [
  {
    id: "cozy",
    label: "Cozy",
    hint: "Warm and nostalgic",
    promise: "Soft memories, small confessions, nothing embarrassing.",
    icon: Heart,
  },
  {
    id: "playful",
    label: "Playful",
    hint: "Silly and mildly embarrassing",
    promise: "The kind of yes that makes you both laugh out loud.",
    icon: Sparkles,
  },
  {
    id: "bold",
    label: "Bold",
    hint: "Brave and a little flirty",
    promise: "Honest little risks, never explicit and never a dare.",
    icon: Flame,
  },
];

const RESULT_COPY: Record<
  Exclude<NhieResult, "missed">,
  { title: string; note: string }
> = {
  both_have: {
    title: "Both of you have.",
    note: "A shared yes. Trade the story while it is fresh.",
  },
  one_has: {
    title: "One of you has.",
    note: "One yes, one never. That is the conversation right there.",
  },
  both_never: {
    title: "Neither of you has.",
    note: "A brand-new experience waiting for one of you.",
  },
};

const ROUND_LABEL: Record<NhieResult, string> = {
  both_have: "Both yes",
  one_has: "One yes",
  both_never: "Neither",
  missed: "Missed",
};

export function nhieResultLabel(result: NhieResult | null): string {
  if (result === "both_have") return "both said yes";
  if (result === "one_has") return "one of you has";
  if (result === "both_never") return "neither of you has";
  return "waiting";
}

export function nhieToneLabel(tone: TodTone | null | undefined): string {
  return TONES.find((item) => item.id === tone)?.label ?? "Playful";
}

function clampRound(nhie: NeverHaveIEverView): number {
  return Math.min(Math.max(nhie.round, 1), nhie.max_rounds);
}

function answeredBy(nhie: NeverHaveIEverView, sessionId: string | null) {
  return nhie.answers.find((item) => item.session_id === sessionId) ?? null;
}

function answerLabel(answer: NhieAnswer | null | undefined): string {
  return answer === "have" ? "I have" : "Never have I";
}

function NhieProgress({ nhie }: { nhie: NeverHaveIEverView }) {
  const current = clampRound(nhie);
  return (
    <span
      className="nhie-progress"
      role="img"
      aria-label={`Prompt ${current} of ${nhie.max_rounds}`}
    >
      {Array.from({ length: nhie.max_rounds }, (_, index) => {
        const closed = nhie.history[index];
        return (
          <i
            key={index}
            className={`nhie-step${
              closed ? ` is-${closed.result}` : ""
            }${nhie.phase !== "complete" && index + 1 === current ? " is-current" : ""}`}
            aria-hidden
          />
        );
      })}
    </span>
  );
}

/**
 * Never Have I Ever. The host picks a tone, the guest accepts, and both people
 * see the same curated prompt. Answers are private until both are locked in;
 * the reveal is the shared moment. There is no winner, so the recap counts
 * shared, split and missed experiences instead of a score.
 */
export function NeverHaveIEverDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  onAnswer,
  onNext,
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
  onAnswer: (gameId: string, answer: NhieAnswer) => boolean;
  onNext: (gameId: string) => boolean;
  onResolve: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onPlayAgain: (tone: TodTone) => boolean;
  onClose: () => void;
}) {
  const nhie =
    game?.game === "never_have_i_ever" ? game.never_have_i_ever ?? null : null;
  const [pending, setPending] = useState<string | null>(null);
  const resolveRef = useRef(onResolve);

  useEffect(() => {
    resolveRef.current = onResolve;
  }, [onResolve]);

  useEffect(() => {
    setPending(null);
  }, [
    game?.game_id,
    game?.status,
    nhie?.round,
    nhie?.phase,
    nhie?.answered_session_ids.join("|"),
    error,
  ]);

  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(() => setPending(null), 8000);
    return () => window.clearTimeout(timer);
  }, [pending]);

  // The sweep is the fallback. One safe nudge at the deadline keeps both
  // clients moving; the server ignores it while the phase is still open.
  useEffect(() => {
    if (
      !game ||
      game.status !== "active" ||
      !nhie ||
      (nhie.phase !== "answering" && nhie.phase !== "reveal") ||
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
  }, [
    game?.game_id,
    game?.status,
    game?.turn_deadline_at,
    nhie?.phase,
    nhie?.round,
  ]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const finished =
    status === "completed" || status === "declined" || status === "abandoned";
  const locked = nhie?.answered_session_ids ?? [];
  const myLocked = Boolean(selfId && locked.includes(selfId));
  const theirLocked = locked.some((id) => id !== selfId);
  const myAnswer = nhie ? answeredBy(nhie, selfId) : null;
  const theirAnswer =
    nhie?.answers.find((item) => item.session_id !== selfId) ?? null;
  const finalRound = nhie ? nhie.round >= nhie.max_rounds : false;

  const run = (label: string, action: () => boolean) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    if (!sent) setPending(null);
    return sent;
  };

  let footer: ReactNode;
  if (!nhie) {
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
          disabled={Boolean(pending)}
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
          {nhie.max_rounds} prompts · private answers · a shared reveal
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
          disabled={Boolean(pending)}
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
          onClick={() => run("again", () => onPlayAgain(nhie.tone))}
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

  if (!nhie) {
    body = (
      <p className="tod-empty" role="alert">
        This game state couldn't be read. Close it and start a new game.
      </p>
    );
  } else if (isInvite) {
    body = (
      <div className="nhie-invite-body">
        <div className="nhie-invite-mark" aria-hidden>
          <Heart size={25} />
        </div>
        <h3>{isHost ? "Invite on its way." : "Never have I ever…"}</h3>
        <p>
          {isHost
            ? `Once ${partnerName} accepts, you both see the same prompt and answer privately. Neither answer appears until you are both locked in, then you reveal together and talk about it.`
            : `${partnerName} wants to trade small confessions. Each prompt takes one tap: I have, or never have I. You only see the other answer when you have both answered.`}
        </p>
        <div className="nhie-invite-facts">
          <span>
            <Sparkles size={13} aria-hidden />
            {nhieToneLabel(nhie.tone)} deck
          </span>
          <span>
            <Clock3 size={13} aria-hidden />
            {nhie.max_rounds} prompts
          </span>
          <span>
            <Lock size={13} aria-hidden />
            Private answers
          </span>
        </div>
        <p className="nhie-invite-note">
          Curated and text-only. No photos, links, contact details or exact
          locations. Questions and answers are erased when the game ends.
        </p>
      </div>
    );
  } else if (status === "declined" || status === "abandoned") {
    const closedCopy =
      status === "declined"
        ? `${partnerName} isn't up for this one right now. The chat carries on.`
        : result?.reason === "left"
          ? "The game closed and its prompts and answers were erased. The conversation is still here."
          : result?.reason === "timeout"
            ? "The game timed out and its prompts and answers were erased. Nothing was lost."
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
  } else if (nhie.phase === "complete" || status === "completed") {
    body = (
      <div className="nhie-complete-body">
        <div className="nhie-recap">
          <span className="nhie-recap-kicker mono">The recap</span>
          <h3>No winner. Just a conversation.</h3>
          <p>
            {nhie.max_rounds} prompts, answered together. Here is how the two of
            you split.
          </p>
          <div className="nhie-counts">
            <span className="nhie-count is-shared">
              <strong>{nhie.both_have_rounds}</strong>
              <small>Both yes</small>
            </span>
            <span className="nhie-count is-split">
              <strong>{nhie.one_has_rounds}</strong>
              <small>One yes</small>
            </span>
            <span className="nhie-count is-never">
              <strong>{nhie.both_never_rounds}</strong>
              <small>Neither</small>
            </span>
            <span className="nhie-count is-missed">
              <strong>{nhie.missed_rounds}</strong>
              <small>Missed</small>
            </span>
          </div>
        </div>

        <div className="nhie-history" aria-label="Prompt-by-prompt results">
          <div className="nhie-history-head">
            <span>Prompt</span>
            <span>Result</span>
          </div>
          {nhie.history.map((entry) => (
            <div className="nhie-history-row" key={entry.round}>
              <span className="mono">
                {String(entry.round).padStart(2, "0")}
              </span>
              <span className={`nhie-history-tag is-${entry.result}`}>
                {entry.result === "missed" ? (
                  <Clock3 size={11} aria-hidden />
                ) : entry.result === "both_never" ? (
                  <X size={11} aria-hidden />
                ) : (
                  <Check size={11} aria-hidden />
                )}
                {ROUND_LABEL[entry.result]}
              </span>
            </div>
          ))}
        </div>

        <p className="nhie-recap-note">
          Prompts and individual answers were erased when the game ended. Only
          these neutral counts and the round-by-round result kinds remain.
        </p>
      </div>
    );
  } else if (nhie.phase === "answering") {
    body = (
      <div className="nhie-play">
        <div className="nhie-meta">
          <span className="nhie-badge">
            <Heart size={13} aria-hidden />
            Never Have I Ever
          </span>
          <span className="nhie-round mono">
            Prompt {clampRound(nhie)} / {nhie.max_rounds}
          </span>
          <NhieProgress nhie={nhie} />
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={5} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <section className="nhie-prompt">
          <span className="nhie-prompt-kicker mono">Never have I ever</span>
          <p>{nhie.prompt?.text ?? "the next prompt is loading"}.</p>
          <span className="nhie-prompt-note">
            Say it out loud, then answer for yourself. Neither answer is shown
            until you are both in.
          </span>
        </section>

        {myLocked ? (
          <div className="nhie-locked" role="status">
            <span className="nhie-locked-mark" aria-hidden>
              <Lock size={18} />
            </span>
            <h3>Your answer is locked.</h3>
            <p>
              {theirLocked
                ? "Both answers are in. The reveal is opening now."
                : `Waiting for ${partnerName}. They only know that you answered, never what you chose.`}
            </p>
            <span className={`nhie-lock${theirLocked ? " is-in" : ""}`}>
              <Lock size={11} aria-hidden />
              {theirLocked
                ? `${partnerName} is in too`
                : `${partnerName} is still deciding`}
            </span>
          </div>
        ) : (
          <div className="nhie-choices" role="group" aria-label="Your answer">
            <button
              type="button"
              className="nhie-choice is-have"
              disabled={Boolean(pending)}
              onClick={() =>
                run("have", () => onAnswer(game.game_id, "have"))
              }
            >
              <span className="nhie-choice-icon">
                <Check size={20} aria-hidden />
              </span>
              <span className="nhie-choice-label">I have</span>
              <span className="nhie-choice-hint">
                Done it, and I'll say so
              </span>
            </button>
            <button
              type="button"
              className="nhie-choice is-never"
              disabled={Boolean(pending)}
              onClick={() =>
                run("never", () => onAnswer(game.game_id, "never"))
              }
            >
              <span className="nhie-choice-icon">
                <X size={20} aria-hidden />
              </span>
              <span className="nhie-choice-label">Never have I</span>
              <span className="nhie-choice-hint">
                Not yet, and I'm curious
              </span>
            </button>
          </div>
        )}

        {!myLocked ? (
          <div className="nhie-status">
            <span>
              <Lock size={11} aria-hidden />
              You: waiting
            </span>
            <span className={theirLocked ? "is-in" : ""}>
              <Lock size={11} aria-hidden />
              {partnerName}: {theirLocked ? "locked in" : "deciding"}
            </span>
          </div>
        ) : null}

        <p className="nhie-footnote">
          <ShieldCheck size={12} aria-hidden />
          One tap, no free text. Your answer stays private until the shared
          reveal, and a missed prompt is never shown.
        </p>
      </div>
    );
  } else if (nhie.result && nhie.result !== "missed") {
    const copy = RESULT_COPY[nhie.result];
    body = (
      <div className="nhie-play">
        <div className="nhie-meta">
          <span className="nhie-badge">
            <Heart size={13} aria-hidden />
            Never Have I Ever
          </span>
          <span className="nhie-round mono">
            Prompt {clampRound(nhie)} / {nhie.max_rounds}
          </span>
          <NhieProgress nhie={nhie} />
          <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <section className={`nhie-result is-${nhie.result}`}>
          <span className="nhie-prompt-kicker mono">The reveal</span>
          <h3>{copy.title}</h3>
          <p>{copy.note}</p>
        </section>

        <div className="nhie-prompt-recap">
          <span>“Never have I ever {nhie.prompt?.text ?? "that"}.”</span>
        </div>

        <div className="nhie-answers">
          <div className={`nhie-answer is-${myAnswer?.answer ?? "never"}`}>
            <span className="nhie-answer-who">You</span>
            <strong>{answerLabel(myAnswer?.answer)}</strong>
          </div>
          <div className={`nhie-answer is-${theirAnswer?.answer ?? "never"}`}>
            <span className="nhie-answer-who">{partnerName}</span>
            <strong>{answerLabel(theirAnswer?.answer)}</strong>
          </div>
        </div>

        <div className="nhie-reveal-actions">
          <span className="nhie-reveal-note">
            No scores and no winner. Either of you can move on.
          </span>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={Boolean(pending)}
            onClick={() => run("next", () => onNext(game.game_id))}
          >
            {pending === "next" ? "Opening…" : finalRound ? "See recap" : "Next prompt"}
            <ArrowRight size={14} aria-hidden />
          </button>
        </div>
      </div>
    );
  } else {
    body = (
      <div className="tod-closed-body">
        <span className="tod-closed-mark" aria-hidden>
          <X size={22} />
        </span>
        <h3>The next prompt is loading.</h3>
        <p>This should only take a moment. The chat stays right where it is.</p>
      </div>
    );
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="Never Have I Ever"
      title={`Never Have I Ever with ${partnerName}`}
      size="lg"
      footer={footer}
    >
      {body}
    </Modal>
  );
}

export function NhieToneDialog({
  open,
  partnerName,
  error,
  onClose,
  onInvite,
}: {
  open: boolean;
  partnerName: string;
  error: string | null;
  onClose: () => void;
  onInvite: (tone: TodTone) => void;
}) {
  const [tone, setTone] = useState<TodTone>("playful");
  const active = TONES.find((item) => item.id === tone) ?? TONES[1];

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="Never Have I Ever"
      title="Pick a vibe"
      footer={
        <>
          <span className="modal-foot-note">
            After you send it, {partnerName} can accept and the first prompt is
            dealt to both of you.
          </span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            Not now
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => onInvite(tone)}
          >
            Send invite
          </button>
        </>
      }
    >
      <p className="nhie-launch-lede">
        Three temperatures, no winners. Pick how honest the room should feel;
        every prompt is curated and every answer stays private until you both
        lock in.
      </p>

      <div className="nhie-tone-grid" role="radiogroup" aria-label="Never Have I Ever tone">
        {TONES.map((item) => {
          const Icon = item.icon;
          const selected = item.id === tone;
          return (
            <button
              key={item.id}
              type="button"
              role="radio"
              aria-checked={selected}
              className={`nhie-tone-card nhie-tone-${item.id}${
                selected ? " is-selected" : ""
              }`}
              onClick={() => setTone(item.id)}
            >
              <span className="nhie-tone-icon">
                <Icon size={18} aria-hidden />
              </span>
              <span className="nhie-tone-label">{item.label}</span>
              <span className="nhie-tone-hint">{item.hint}</span>
              <span className="nhie-tone-check" aria-hidden>
                <Check size={13} />
              </span>
            </button>
          );
        })}
      </div>

      <div className={`nhie-tone-preview nhie-tone-${tone}`} aria-live="polite">
        <Sparkles size={14} aria-hidden />
        <p>{active.promise}</p>
      </div>

      {error ? (
        <p className="gate-error" role="alert">
          {error}
        </p>
      ) : null}

      <p className="nhie-safety-line">
        Curated, text-only prompts. No photos, links, contact details, exact
        locations or dares to leave the chat. Answering honestly is optional,
        and either person can end the game at any time.
      </p>
    </Modal>
  );
}
