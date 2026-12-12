import {
  Check,
  Clock3,
  Eye,
  ListChecks,
  Lock,
  PenLine,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type {
  GameResultPayload,
  GameView,
  TwoLiesRound,
  TwoLiesSet,
  TwoLiesView,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const MAX_STATEMENT = 90;
const EMPTY_DRAFT: [string, string, string] = ["", "", ""];

function emptyDraft(): [string, string, string] {
  return [...EMPTY_DRAFT];
}

function normalize(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function draftProblem(draft: [string, string, string]): string | null {
  const clean = draft.map(normalize);
  if (clean.some((value) => value.length === 0)) {
    return "Fill all three boxes before you lock them in.";
  }
  if (clean.some((value) => value.length < 2)) {
    return "Each statement needs at least two characters.";
  }
  if (clean.some((value) => value.length > MAX_STATEMENT)) {
    return `Keep each statement under ${MAX_STATEMENT} characters.`;
  }
  if (new Set(clean.map((value) => value.toLocaleLowerCase())).size !== 3) {
    return "Make all three statements different.";
  }
  return null;
}

function clampRound(tl: TwoLiesView): number {
  return Math.min(Math.max(tl.round, 1), tl.max_rounds);
}

function scores(
  tl: TwoLiesView,
  game: GameView,
  selfId: string | null,
): { self: number; partner: number } {
  const selfIsHost = selfId === game.host_session_id;
  return {
    self: selfIsHost ? tl.host_score : tl.guest_score,
    partner: selfIsHost ? tl.guest_score : tl.host_score,
  };
}

function roundMine(
  entry: TwoLiesRound,
  game: GameView,
  selfId: string | null,
): boolean {
  return selfId === game.host_session_id
    ? entry.host_correct
    : entry.guest_correct;
}

function roundTheirs(
  entry: TwoLiesRound,
  game: GameView,
  selfId: string | null,
): boolean {
  return selfId === game.host_session_id
    ? entry.guest_correct
    : entry.host_correct;
}

function TwoLiesProgress({ tl }: { tl: TwoLiesView }) {
  const current = clampRound(tl);
  return (
    <span
      className="tl-progress"
      role="img"
      aria-label={`Round ${current} of ${tl.max_rounds}`}
    >
      {Array.from({ length: tl.max_rounds }, (_, index) => {
        const closed = tl.history[index];
        return (
          <i
            key={index}
            className={`tl-step${
              closed ? ` is-${closed.status === "missed" ? "missed" : "scored"}` : ""
            }${
              tl.phase !== "complete" && index + 1 === current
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

function WaitingLock({
  partnerName,
  submitted,
}: {
  partnerName: string;
  submitted: boolean;
}) {
  return (
    <span className={`tl-lock${submitted ? " is-in" : ""}`}>
      <Lock size={11} aria-hidden />
      {submitted ? `${partnerName} is in` : `${partnerName} is still writing`}
    </span>
  );
}

function RevealSet({
  set,
  title,
  guessId,
  guessLabel,
  partnerName,
}: {
  set: TwoLiesSet;
  title: string;
  guessId: string | null;
  guessLabel: string;
  partnerName: string;
}) {
  return (
    <section className="tl-reveal-set">
      <header className="tl-reveal-set-head">
        <span>{title}</span>
        <small>{title === "Your three" ? "You wrote these" : `${partnerName}'s set`}</small>
      </header>
      <ol className="tl-reveal-list">
        {set.statements.map((statement, index) => {
          const isTruth = statement.id === set.truth_id;
          const picked = statement.id === guessId;
          return (
            <li
              key={statement.id}
              className={`tl-reveal-row${isTruth ? " is-truth" : ""}${
                picked ? " is-picked" : ""
              }`}
            >
              <span className="tl-reveal-no mono">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="tl-reveal-text">{statement.text}</span>
              <span className={`tl-reveal-tag${isTruth ? " is-truth" : ""}`}>
                {isTruth ? <Check size={11} aria-hidden /> : null}
                {isTruth ? "Truth" : "Lie"}
              </span>
              {picked ? (
                <span className="tl-reveal-pick">{guessLabel}</span>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/**
 * One Truth, Two Lies. Both people write at once, the server shuffles the
 * three statements, and the only thing the partner sees before the reveal is
 * that a set or a guess arrived. The panel keeps its own draft and guess state
 * so the screen never jumps while the other person is deciding.
 */
export function TwoLiesDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  onWrite,
  onGuess,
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
  onWrite: (gameId: string, statements: string[]) => boolean;
  onGuess: (gameId: string, statementId: string) => boolean;
  onResolve: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onPlayAgain: () => boolean;
  onClose: () => void;
}) {
  const tl = game?.game === "two_lies" ? game.two_lies ?? null : null;
  const [pending, setPending] = useState<string | null>(null);
  const [draft, setDraft] = useState<[string, string, string]>(emptyDraft);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const resolveRef = useRef(onResolve);

  useEffect(() => {
    resolveRef.current = onResolve;
  }, [onResolve]);

  const submittedKey = (tl?.submitted_session_ids ?? []).join("|");
  const guessedKey = (tl?.guessed_session_ids ?? []).join("|");

  useEffect(() => {
    setPending(null);
  }, [
    game?.game_id,
    game?.status,
    tl?.round,
    tl?.phase,
    submittedKey,
    guessedKey,
    error,
  ]);

  useEffect(() => {
    // A new round or phase means the old draft and guess no longer belong to
    // the question on screen.
    setDraft(emptyDraft());
    setDraftError(null);
    setPicked(null);
  }, [game?.game_id, tl?.round, tl?.phase]);

  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(() => setPending(null), 8000);
    return () => window.clearTimeout(timer);
  }, [pending]);

  // The sweep is the fallback. A single safe nudge at the deadline keeps both
  // clients moving; the server ignores it while the phase is still open.
  useEffect(() => {
    if (
      !game ||
      game.status !== "active" ||
      !tl ||
      (tl.phase !== "writing" &&
        tl.phase !== "guessing" &&
        tl.phase !== "reveal") ||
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
    tl?.phase,
    tl?.round,
  ]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const finished =
    status === "completed" || status === "declined" || status === "abandoned";

  const submitted = tl?.submitted_session_ids ?? [];
  const mySubmitted = Boolean(selfId && submitted.includes(selfId));
  const theirSubmitted = submitted.some((id) => id !== selfId);
  const draftEmpty = draft.some((value) => normalize(value).length === 0);
  const guessed = tl?.guessed_session_ids ?? [];
  const myGuessed = Boolean(selfId && guessed.includes(selfId));
  const theirGuessed = guessed.some((id) => id !== selfId);
  const partnerSet =
    tl?.sets.find((set) => set.author_session_id !== selfId) ?? null;
  const mySet = tl?.sets.find((set) => set.author_session_id === selfId) ?? null;
  const myGuess =
    tl?.guesses.find((item) => item.session_id === selfId) ?? null;
  const theirGuess =
    tl?.guesses.find((item) => item.session_id !== selfId) ?? null;
  const score = tl ? scores(tl, game, selfId) : { self: 0, partner: 0 };

  const run = (label: string, action: () => boolean) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    if (!sent) setPending(null);
    return sent;
  };

  const submitDraft = () => {
    if (!tl || pending || mySubmitted) return;
    const problem = draftProblem(draft);
    if (problem) {
      setDraftError(problem);
      return;
    }
    setDraftError(null);
    const clean = draft.map(normalize);
    run("write", () => onWrite(game.game_id, clean));
  };

  let footer: ReactNode;
  if (!tl) {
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
          {tl.max_rounds} rounds · truth, lie, lie · one guess each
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

  if (!tl) {
    body = (
      <p className="tod-empty" role="alert">
        This game state couldn't be read. Close it and start a new game.
      </p>
    );
  } else if (isInvite) {
    body = (
      <div className="tl-invite-body">
        <div className="tl-invite-mark" aria-hidden>
          <ListChecks size={25} />
        </div>
        <h3>{isHost ? "Invite on its way." : "One truth, two lies?"}</h3>
        <p>
          {isHost
            ? `Once ${partnerName} accepts, you both get the same topic and a short clock to write one truth and two lies. Their three statements are shuffled before you see them, and you get one guess each round.`
            : `${partnerName} wants to see how well you know them. Each round gives you a topic, three boxes for your own truth and lies, then one guess at their truth.`}
        </p>
        <div className="tl-invite-facts">
          <span>
            <ListChecks size={13} aria-hidden />
            {tl.max_rounds} rounds
          </span>
          <span>
            <Clock3 size={13} aria-hidden />
            Timed writing
          </span>
          <span>
            <Eye size={13} aria-hidden />
            One guess each
          </span>
        </div>
        <p className="tl-invite-note">
          The first box is your truth, the other two are lies. No links, handles
          or contact details. Topics and statements are erased when the game
          ends.
        </p>
      </div>
    );
  } else if (status === "declined" || status === "abandoned") {
    const closedCopy =
      status === "declined"
        ? `${partnerName} isn't up for this one right now. The chat carries on.`
        : result?.reason === "left"
          ? "The game closed and its topics and statements were erased. The conversation is still here."
          : result?.reason === "timeout"
            ? "The game timed out and its topics and statements were erased. Nothing was lost."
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
  } else if (tl.phase === "complete" || status === "completed") {
    const summary =
      score.self === score.partner
        ? score.self === 0
          ? "No truths found this time. The chat is still here."
          : `A dead heat. You each read the other ${score.self} time${
              score.self === 1 ? "" : "s"
            }.`
        : score.self > score.partner
          ? `You found ${partnerName}'s truth ${score.self} time${
              score.self === 1 ? "" : "s"
            }; they found yours ${score.partner}.`
          : `${partnerName} found your truth ${score.partner} time${
              score.partner === 1 ? "" : "s"
            }; you found theirs ${score.self}.`;

    body = (
      <div className="tl-complete-body">
        <div className="tl-final">
          <span className="tl-final-kicker mono">Final score</span>
          <div className="tl-final-score">
            <span className="tl-final-side">
              <strong>{score.self}</strong>
              <small>You</small>
            </span>
            <span className="tl-final-vs mono">out of {tl.max_rounds}</span>
            <span className="tl-final-side is-partner">
              <strong>{score.partner}</strong>
              <small>{partnerName}</small>
            </span>
          </div>
          <p>{summary}</p>
        </div>

        <div className="tl-history" aria-label="Round-by-round results">
          <div className="tl-history-head">
            <span>Round</span>
            <span>You</span>
            <span>{partnerName}</span>
          </div>
          {tl.history.map((entry) => {
            const mine = roundMine(entry, game, selfId);
            const theirs = roundTheirs(entry, game, selfId);
            const missed = entry.status === "missed";
            return (
              <div className="tl-history-row" key={entry.round}>
                <span className="mono">
                  {String(entry.round).padStart(2, "0")}
                </span>
                <span
                  className={`tl-history-mark${
                    missed ? " is-missed" : mine ? " is-correct" : " is-wrong"
                  }`}
                  title={
                    missed
                      ? "The round was missed"
                      : mine
                        ? "You found their truth"
                        : "You missed their truth"
                  }
                >
                  {missed ? "–" : mine ? <Check size={12} /> : <X size={12} />}
                </span>
                <span
                  className={`tl-history-mark${
                    missed
                      ? " is-missed"
                      : theirs
                        ? " is-correct"
                        : " is-wrong"
                  }`}
                  title={
                    missed
                      ? "The round was missed"
                      : theirs
                        ? "They found your truth"
                        : "They missed your truth"
                  }
                >
                  {missed ? "–" : theirs ? <Check size={12} /> : <X size={12} />}
                </span>
              </div>
            );
          })}
        </div>

        <p className="tl-recap-note">
          Topics, statements and guesses were erased when the game ended. Only
          this shared scoreline remains.
        </p>
      </div>
    );
  } else if (tl.phase === "writing") {
    body = (
      <div className="tl-play">
        <div className="tl-meta">
          <span className="tl-badge">
            <ListChecks size={13} aria-hidden />
            One Truth, Two Lies
          </span>
          <span className="tl-round mono">
            Round {clampRound(tl)} / {tl.max_rounds}
          </span>
          <TwoLiesProgress tl={tl} />
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={15} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <section className="tl-topic">
          <span className="tl-topic-kicker mono">Write about</span>
          <p>{tl.topic?.text ?? "this round's topic"}</p>
          <span className="tl-topic-note">
            One truth, two lies. The first box is the true one.
          </span>
        </section>

        {mySubmitted ? (
          <div className="tl-submitted" role="status">
            <span className="tl-submitted-mark" aria-hidden>
              <Lock size={18} />
            </span>
            <h3>Your three are in.</h3>
            <p>
              They're shuffled before {partnerName} sees them, so position gives
              nothing away. The truth stays hidden until you both guess.
            </p>
            <span className={`tl-lock${theirSubmitted ? " is-in" : ""}`}>
              <Lock size={11} aria-hidden />
              {theirSubmitted
                ? `${partnerName} is in too`
                : `${partnerName} is still writing`}
            </span>
          </div>
        ) : (
          <form
            className="tl-write"
            onSubmit={(event) => {
              event.preventDefault();
              submitDraft();
            }}
          >
            <div className="tl-fields">
              {draft.map((value, index) => {
                const isTruth = index === 0;
                const clean = normalize(value);
                return (
                  <label
                    className={`tl-field${isTruth ? " is-truth" : " is-lie"}`}
                    key={index}
                  >
                    <span className="tl-field-head">
                      <span className="tl-field-no mono">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="tl-field-label">
                        {isTruth ? "Truth" : "Lie"}
                      </span>
                      <span className="tl-field-hint">
                        {isTruth
                          ? "The one true sentence"
                          : "A convincing invention"}
                      </span>
                      <span className="tl-char-count mono">
                        {clean.length}/{MAX_STATEMENT}
                      </span>
                    </span>
                    <input
                      className="tl-input"
                      type="text"
                      value={value}
                      maxLength={MAX_STATEMENT}
                      disabled={Boolean(pending)}
                      aria-label={`Statement ${index + 1}: ${
                        isTruth ? "truth" : "lie"
                      }`}
                      placeholder={
                        isTruth
                          ? `One true thing about ${tl.topic?.text ?? "it"}`
                          : `A believable lie about ${tl.topic?.text ?? "it"}`
                      }
                      autoComplete="off"
                      onChange={(event) => {
                        const next: [string, string, string] = [
                          draft[0],
                          draft[1],
                          draft[2],
                        ];
                        next[index] = event.target.value;
                        setDraft(next);
                        if (draftError) setDraftError(null);
                      }}
                    />
                  </label>
                );
              })}
            </div>

            {draftError ? (
              <p className="gate-error" role="alert">
                {draftError}
              </p>
            ) : null}

            <div className="tl-write-actions">
              <span className="tl-write-note">
                <ShieldCheck size={12} aria-hidden />
                {draftEmpty
                  ? "Fill all three boxes before you can lock them in."
                  : `No links, handles or contact details. Only ${partnerName} sees these during the game.`}
              </span>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={Boolean(pending) || draftEmpty}
              >
                <PenLine size={14} aria-hidden />
                {pending === "write" ? "Locking in…" : "Lock in my three"}
              </button>
            </div>

            <div className="tl-status">
              <span className={mySubmitted ? "is-in" : ""}>
                <Lock size={12} aria-hidden />
                You: {mySubmitted ? "locked in" : "writing"}
              </span>
              <WaitingLock
                partnerName={partnerName}
                submitted={theirSubmitted}
              />
            </div>
          </form>
        )}
      </div>
    );
  } else if (tl.phase === "guessing") {
    body = (
      <div className="tl-play">
        <div className="tl-meta">
          <span className="tl-badge">
            <ListChecks size={13} aria-hidden />
            One Truth, Two Lies
          </span>
          <span className="tl-round mono">
            Round {clampRound(tl)} / {tl.max_rounds}
          </span>
          <TwoLiesProgress tl={tl} />
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={8} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <section className="tl-topic is-guess">
          <span className="tl-topic-kicker mono">Their three</span>
          <p>{tl.topic?.text ?? "this round's topic"}</p>
          <span className="tl-topic-note">
            One of these is true. You get one guess.
          </span>
        </section>

        {partnerSet ? (
          <>
            <div
              className="tl-guess-list"
              role="radiogroup"
              aria-label={`Which of ${partnerName}'s statements is true?`}
            >
              {partnerSet.statements.map((statement, index) => {
                const chosen = picked === statement.id;
                return (
                  <button
                    key={statement.id}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    className={`tl-guess${chosen ? " is-picked" : ""}`}
                    disabled={myGuessed || Boolean(pending)}
                    onClick={() => {
                      if (myGuessed || pending) return;
                      setPicked(statement.id);
                      setDraftError(null);
                    }}
                  >
                    <span className="tl-guess-no mono">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span className="tl-guess-text">{statement.text}</span>
                    <span className="tl-guess-check" aria-hidden>
                      {chosen ? <Check size={14} /> : null}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="tl-guess-actions">
              <span className={myGuessed ? "is-in" : ""}>
                <Lock size={12} aria-hidden />
                {myGuessed
                  ? "Your guess is locked in"
                  : "Pick the one you think is true"}
              </span>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={!picked || myGuessed || Boolean(pending)}
                onClick={() => {
                  if (!picked || myGuessed || pending) return;
                  run("guess", () => onGuess(game.game_id, picked));
                }}
              >
                <Eye size={14} aria-hidden />
                {myGuessed
                  ? "Guess locked"
                  : pending === "guess"
                    ? "Locking in…"
                    : "Lock my guess"}
              </button>
            </div>

            <div className="tl-status">
              <span className={myGuessed ? "is-in" : ""}>
                <Lock size={12} aria-hidden />
                You: {myGuessed ? "locked in" : "choosing"}
              </span>
              <span className={theirGuessed ? "is-in" : ""}>
                <Lock size={12} aria-hidden />
                {partnerName}: {theirGuessed ? "locked in" : "still choosing"}
              </span>
            </div>
          </>
        ) : (
          <div className="tl-waiting-card" role="status">
            <Sparkles size={22} aria-hidden />
            <h3>Their three are on the way.</h3>
            <p>The round opens as soon as both sets are in.</p>
          </div>
        )}

        <p className="tl-footnote">
          <ShieldCheck size={12} aria-hidden />
          Your own three are locked. You'll see both sets and the truth at the
          same moment.
        </p>
      </div>
    );
  } else if (tl.phase === "reveal") {
    const last = tl.history[tl.history.length - 1] ?? null;
    const missed = last?.status === "missed";
    const mine = last ? roundMine(last, game, selfId) : false;
    const theirs = last ? roundTheirs(last, game, selfId) : false;
    const outcome = missed
      ? "The round was missed and both score zero."
      : mine && theirs
        ? "You both read each other. One point each."
        : mine
          ? "You found their truth. They missed yours."
          : theirs
            ? "They found your truth. You missed theirs."
            : "Neither of you found the truth this round.";

    body = (
      <div className="tl-play">
        <div className="tl-meta">
          <span className="tl-badge">
            <ListChecks size={13} aria-hidden />
            One Truth, Two Lies
          </span>
          <span className="tl-round mono">
            Round {clampRound(tl)} / {tl.max_rounds}
          </span>
          <TwoLiesProgress tl={tl} />
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={4} />
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <div className="tl-scoreline" aria-label="Current score">
          <span>
            <small>You</small>
            <strong>{score.self}</strong>
          </span>
          <span className="tl-scoreline-note mono">read</span>
          <span className="is-partner">
            <small>{partnerName}</small>
            <strong>{score.partner}</strong>
          </span>
        </div>

        <div className="tl-reveal-grid">
          {mySet ? (
            <RevealSet
              set={mySet}
              title="Your three"
              guessId={theirGuess?.statement_id ?? null}
              guessLabel={`${partnerName} picked this`}
              partnerName={partnerName}
            />
          ) : null}
          {partnerSet ? (
            <RevealSet
              set={partnerSet}
              title={`${partnerName}'s three`}
              guessId={myGuess?.statement_id ?? null}
              guessLabel="You picked this"
              partnerName={partnerName}
            />
          ) : null}
        </div>

        <p className={`tl-outcome${missed ? " is-missed" : ""}`}>{outcome}</p>
        <p className="tl-footnote">
          The next topic arrives automatically. Scores are shared; statement
          text is erased when the game ends.
        </p>
      </div>
    );
  } else {
    body = (
      <div className="tl-play tl-waiting-body">
        <div className="tl-meta">
          <span className="tl-badge">
            <ListChecks size={13} aria-hidden />
            One Truth, Two Lies
          </span>
          <span className="tl-round mono">
            Round {clampRound(tl)} / {tl.max_rounds}
          </span>
        </div>
        <div className="tl-waiting-card" role="status">
          <Sparkles size={22} aria-hidden />
          <h3>The next topic is on its way.</h3>
          <p>Both of you will get the same prompt at the same time.</p>
        </div>
      </div>
    );
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`One Truth, Two Lies with ${partnerName}`}
      footer={footer}
    >
      {body}
    </Modal>
  );
}
