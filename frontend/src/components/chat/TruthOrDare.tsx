import {
  ArrowRight,
  Check,
  Dices,
  Flame,
  HeartHandshake,
  HelpCircle,
  Laugh,
  Lock,
  Moon,
  RefreshCw,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import type {
  GameNudge,
  GameResultPayload,
  GameView,
  TodFormat,
  TodHistory,
  TodMode,
  TodTone,
  TruthOrDareView,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

export const TOD_TONES: Array<{
  id: TodTone;
  label: string;
  hint: string;
  promise: string;
  icon: typeof Moon;
}> = [
  {
    id: "cozy",
    label: "Cozy",
    hint: "Soft and low-pressure",
    promise: "Warm questions and gentle dares for a quiet chat.",
    icon: Moon,
  },
  {
    id: "playful",
    label: "Playful",
    hint: "Silly and a little chaotic",
    promise: "Silly prompts, tiny performances, and easy laughs.",
    icon: Laugh,
  },
  {
    id: "bold",
    label: "Bold",
    hint: "Flirty and honest",
    promise: "A little braver. Nothing explicit, nothing forced.",
    icon: Flame,
  },
];

const FORMAT_COPY: Record<
  TodFormat,
  { label: string; kicker: string; text: string; icon: typeof Dices }
> = {
  curated: {
    label: "Curated deck",
    kicker: "Programmed",
    text: "Three tone-matched cards are dealt each round. No writing needed.",
    icon: Dices,
  },
  custom: {
    label: "Write your own",
    kicker: "Customized",
    text: "The giver writes a short prompt for the taker every round.",
    icon: Send,
  },
};

const MODE_COPY: Record<TodTone, Record<TodMode, string>> = {
  cozy: {
    truth: "A warm question. Answer honestly, at your own pace.",
    dare: "A small, gentle thing to do right here in the chat.",
  },
  playful: {
    truth: "A nosy little question. Keep it light.",
    dare: "A tiny performance. Embarrassing is the point.",
  },
  bold: {
    truth: "A braver question. Share only what feels right.",
    dare: "A flirty line or honest compliment. Keep it kind.",
  },
};

const HISTORY_LABEL: Record<TodHistory["status"], string> = {
  answered: "Answered",
  passed: "Passed",
  timeout: "Time ran out",
};

const MAX_CUSTOM_CHARS = 180;
const MAX_ANSWER_CHARS = 500;
const NUDGE_COOLDOWN_SECONDS = 30;

export interface TodChoice {
  promptId?: string;
  customText?: string;
}

export function todToneLabel(tone: TodTone | null | undefined): string {
  return TOD_TONES.find((item) => item.id === tone)?.label ?? "Playful";
}

function ToneGlyph({ tone, size = 15 }: { tone: TodTone; size?: number }) {
  const Icon = TOD_TONES.find((item) => item.id === tone)?.icon ?? Sparkles;
  return <Icon size={size} aria-hidden />;
}

function otherName(name: string, fallback = "They"): string {
  return name || fallback;
}

function clampRound(tod: TruthOrDareView): number {
  return Math.min(Math.max(tod.round, 1), tod.max_rounds);
}

export function TodToneDialog({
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
  const active = TOD_TONES.find((item) => item.id === tone) ?? TOD_TONES[1];

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="Truth or Dare"
      title="Set the mood"
      footer={
        <>
          <span className="modal-foot-note">
            After you send it, {partnerName} can accept and you both get five
            seconds to pick the format.
          </span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            Not now
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => onInvite(tone)}
          >
            <Send size={14} aria-hidden />
            Send invite
          </button>
        </>
      }
    >
      <p className="tod-launch-lede">
        Three moods, one conversation. Pick the temperature and keep every card
        inside this chat.
      </p>

      <div className="tod-tone-grid" role="radiogroup" aria-label="Truth or Dare tone">
        {TOD_TONES.map((item) => {
          const Icon = item.icon;
          const selected = item.id === tone;
          return (
            <button
              key={item.id}
              type="button"
              role="radio"
              aria-checked={selected}
              className={`tod-tone-card tod-tone-${item.id}${
                selected ? " is-selected" : ""
              }`}
              onClick={() => setTone(item.id)}
            >
              <span className="tod-tone-icon">
                <Icon size={18} aria-hidden />
              </span>
              <span className="tod-tone-label">{item.label}</span>
              <span className="tod-tone-hint">{item.hint}</span>
              <span className="tod-tone-check" aria-hidden>
                <Check size={13} />
              </span>
            </button>
          );
        })}
      </div>

      <div className={`tod-tone-preview tod-tone-${tone}`} aria-live="polite">
        <Sparkles size={14} aria-hidden />
        <p>{active.promise}</p>
      </div>

      {error ? (
        <p className="gate-error" role="alert">
          {error}
        </p>
      ) : null}

      <p className="tod-safety-line">
        Curated is the default, with a written option if you both choose it. No
        photos, links, or contact details, and no dares that ask you to leave the
        chat. Passing any round is always okay.
      </p>
    </Modal>
  );
}

export function NudgeButton({
  partnerName,
  disabled,
  onNudge,
}: {
  partnerName: string;
  disabled?: boolean;
  onNudge: () => boolean | void;
}) {
  const [sentAt, setSentAt] = useState(0);
  const [, setTick] = useState(0);

  useEffect(() => {
    if (!sentAt) return;
    const timer = window.setInterval(() => setTick((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [sentAt]);

  const left = sentAt
    ? Math.max(
        0,
        NUDGE_COOLDOWN_SECONDS - Math.floor((Date.now() - sentAt) / 1000),
      )
    : 0;

  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm tod-nudge"
      disabled={disabled || left > 0}
      onClick={() => {
        // Only start the local cooldown if the frame actually left the socket.
        // Otherwise an offline tap would lock the button for 30 seconds.
        if (onNudge() !== false) setSentAt(Date.now());
      }}
      title={`Gently let ${partnerName} know you're ready`}
    >
      <Send size={13} aria-hidden />
      {left > 0 ? `Nudged · ${left}s` : "Nudge"}
    </button>
  );
}

function TodProgress({ tod }: { tod: TruthOrDareView }) {
  const statusByRound = new Map(
    tod.history.map((entry) => [entry.round, entry.status]),
  );
  const current = clampRound(tod);
  return (
    <span
      className="tod-progress"
      role="img"
      aria-label={`Round ${current} of ${tod.max_rounds}`}
    >
      {Array.from({ length: tod.max_rounds }, (_, index) => {
        const round = index + 1;
        const status = statusByRound.get(round);
        return (
          <i
            key={round}
            className={`tod-step${status ? ` is-${status}` : ""}${
              tod.phase !== "complete" && round === current ? " is-current" : ""
            }`}
            aria-hidden
          />
        );
      })}
    </span>
  );
}

function ModeBadge({ mode }: { mode: TodMode }) {
  return (
    <span className={`tod-mode-badge is-${mode}`}>
      {mode === "truth" ? (
        <HelpCircle size={11} aria-hidden />
      ) : (
        <Flame size={11} aria-hidden />
      )}
      {mode === "truth" ? "Truth" : "Dare"}
    </span>
  );
}

function FaceDownCards({
  mode,
  partnerName,
  choosing = false,
}: {
  mode: TodMode | null;
  partnerName: string;
  choosing?: boolean;
}) {
  return (
    <div className="tod-facedown-wrap" role="status">
      <div className="tod-stack" aria-hidden>
        <span className="tod-facedown is-back-two" />
        <span className="tod-facedown is-back-one" />
        <span className={`tod-facedown is-front${mode ? ` is-${mode}` : ""}`}>
          {mode === "dare" ? (
            <Flame size={24} />
          ) : mode === "truth" ? (
            <HelpCircle size={24} />
          ) : (
            <Dices size={24} />
          )}
        </span>
      </div>
      <p>
        <strong>{otherName(partnerName)}</strong>{" "}
        {choosing
          ? "is choosing truth or dare…"
          : mode
            ? `is preparing a ${mode}…`
            : "is choosing the format…"}
      </p>
      <span className="tod-facedown-note">No peeking. It stays a surprise.</span>
    </div>
  );
}

function HistoryList({
  history,
  selfId,
  partnerName,
}: {
  history: TodHistory[];
  selfId: string | null;
  partnerName: string;
}) {
  if (history.length === 0) return null;
  return (
    <div className="tod-history">
      <span className="tod-section-label">The transcript</span>
      <ol>
        {history.map((entry, index) => {
          const giver =
            entry.giver_session_id === selfId ? "You" : partnerName;
          return (
            <li key={`${entry.round}-${index}`} className="tod-history-row">
              <span className="tod-history-round mono">
                {String(entry.round).padStart(2, "0")}
              </span>
              <span className="tod-history-body">
                <span className="tod-history-meta">
                  {entry.mode ? <ModeBadge mode={entry.mode} /> : null}
                  <span className={`tod-history-status is-${entry.status}`}>
                    {HISTORY_LABEL[entry.status]}
                  </span>
                  <span className="tod-history-actor">{giver} gave</span>
                </span>
                {entry.prompt_text ? (
                  <span className="tod-history-text">“{entry.prompt_text}”</span>
                ) : (
                  <span className="tod-history-text is-empty">
                    No prompt was sent before the timer.
                  </span>
                )}
                {entry.status === "answered" && entry.answer_text ? (
                  <span className="tod-history-answer">
                    {entry.giver_session_id === selfId ? partnerName : "You"}:{" "}
                    “{entry.answer_text}”
                  </span>
                ) : entry.status === "passed" ? (
                  <span className="tod-history-answer is-empty">
                    Passed privately. Nothing was posted.
                  </span>
                ) : null}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="tod-history-foot">
        This transcript lives only while the game is open. It is erased when the
        game ends.
      </p>
    </div>
  );
}

function resultCopy(
  game: GameView,
  result: GameResultPayload | null,
  partnerName: string,
): string {
  if (game.status === "declined") {
    return `${partnerName} isn't up for a game right now. The chat carries on.`;
  }
  if (game.status === "abandoned") {
    switch (result?.reason) {
      case "left":
        return "The game closed and its prompts were erased. The conversation is still here.";
      case "timeout":
        return "The game timed out and its prompts were erased. Nothing was lost.";
      case "expired":
        return "The invite expired before anyone accepted.";
      case "error":
        return "The game hit a small problem and closed.";
      default:
        return "This game is closed.";
    }
  }
  return "";
}

export function TruthOrDareDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  nudge,
  onVoteFormat,
  onResolveVote,
  onDraw,
  onChoose,
  onAnswer,
  onPass,
  onAccept,
  onDecline,
  onLeave,
  onNudge,
  onPlayAgain,
  onClose,
}: {
  open: boolean;
  game: GameView | null;
  result: GameResultPayload | null;
  selfId: string | null;
  partnerName: string;
  error: string | null;
  nudge: GameNudge | null;
  onVoteFormat: (gameId: string, format: TodFormat) => boolean;
  onResolveVote: (gameId: string) => boolean;
  onDraw: (gameId: string, mode: TodMode) => boolean;
  onChoose: (gameId: string, choice: TodChoice) => boolean;
  onAnswer: (gameId: string, text: string) => boolean;
  onPass: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onNudge: (gameId: string) => boolean;
  onPlayAgain: (tone: TodTone) => boolean;
  onClose: () => void;
}) {
  const tod = game?.game === "truth_or_dare" ? game.truth_or_dare ?? null : null;
  const [customText, setCustomText] = useState("");
  const [answerText, setAnswerText] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  // The parent passes a fresh callback every render, so hold the latest one in
  // a ref. Otherwise ordinary re-renders would keep resetting the vote timer.
  const resolveVoteRef = useRef(onResolveVote);

  useEffect(() => {
    resolveVoteRef.current = onResolveVote;
  }, [onResolveVote]);

  useEffect(() => {
    setCustomText("");
    setAnswerText("");
  }, [game?.game_id, tod?.round, tod?.round_mode, tod?.phase]);

  useEffect(() => {
    setAnswerText("");
  }, [tod?.prompt?.id]);

  useEffect(() => {
    setPending(null);
  }, [
    tod?.phase,
    tod?.round,
    tod?.round_mode,
    tod?.options,
    tod?.votes,
    game?.status,
    error,
  ]);

  // A frame that never reaches the server must not leave a control spinning.
  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(() => setPending(null), 8000);
    return () => window.clearTimeout(timer);
  }, [pending]);

  // The server owns the five-second vote deadline, but the maintenance sweep
  // only runs once a minute. A single safe call at the deadline keeps both
  // clients moving; the server ignores it if the deadline has not passed.
  useEffect(() => {
    if (
      !game ||
      game.status !== "active" ||
      tod?.phase !== "mode_vote" ||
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
      () => resolveVoteRef.current(gameId),
      delay + 250,
    );
    return () => window.clearTimeout(timer);
  }, [game?.game_id, game?.status, game?.turn_deadline_at, tod?.phase]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const finished =
    status === "completed" || status === "declined" || status === "abandoned";
  const isGiver = tod?.giver_session_id === selfId;
  const isTaker = tod?.taker_session_id === selfId;
  const receivedNudge =
    nudge?.gameId === game.game_id && nudge.bySessionId !== selfId;
  const myVote = tod?.votes.find((vote) => vote.session_id === selfId) ?? null;
  const theirVote =
    tod?.votes.find((vote) => vote.session_id !== selfId) ?? null;

  const run = (label: string, action: () => boolean) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    // A closed socket returns false. Do not leave the panel spinning forever.
    if (!sent) setPending(null);
    return sent;
  };

  let footer: ReactNode;
  if (!tod) {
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
          stays as it is.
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
          {todToneLabel(tod.tone)} · {tod.max_rounds} rounds · you choose first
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
          Unranked and optional. The chat is never interrupted.
        </span>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={Boolean(pending)}
          onClick={() => run("again", () => onPlayAgain(tod.tone))}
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

  if (!tod) {
    body = (
      <p className="tod-empty" role="alert">
        This game state couldn't be read. Close it and start a new game.
      </p>
    );
  } else if (isInvite) {
    body = (
      <div className="tod-invite-body">
        <div className={`tod-invite-seal tod-tone-${tod.tone}`}>
          <ToneGlyph tone={tod.tone} size={26} />
        </div>
        <h3>
          {isHost ? "Invite on its way." : "You're invited to Truth or Dare."}
        </h3>
        <p>
          {isHost
            ? `You picked a ${todToneLabel(tod.tone).toLowerCase()} deck. Once ${partnerName} accepts, you both vote on the format, then ${partnerName} chooses truth or dare and you give the opening prompt.`
            : `${partnerName} picked a ${todToneLabel(tod.tone).toLowerCase()} deck. You vote on the format first, then you choose truth or dare and ${partnerName} gives the opening prompt.`}
        </p>
        <div className="tod-invite-facts">
          <span>
            <ToneGlyph tone={tod.tone} size={13} />
            {todToneLabel(tod.tone)}
          </span>
          <span>
            <Dices size={13} aria-hidden />
            {tod.max_rounds} rounds
          </span>
          <span>
            <HeartHandshake size={13} aria-hidden />
            Pass any time
          </span>
        </div>
        <p className="tod-invite-note">
          Curated deck or your own prompts, decided together.
        </p>
      </div>
    );
  } else if (status === "declined" || status === "abandoned") {
    body = (
      <div className="tod-closed-body">
        <span className="tod-closed-mark" aria-hidden>
          <X size={22} />
        </span>
        <h3>Nothing lost.</h3>
        <p>{resultCopy(game, result, partnerName)}</p>
        <p className="tod-closed-foot">
          Game panels close with the conversation and never change your rating
          or Spark.
        </p>
      </div>
    );
  } else if (tod.phase === "complete" || status === "completed") {
    body = (
      <div className="tod-complete-body">
        <div className="tod-complete-head">
          <span className={`tod-complete-seal tod-tone-${tod.tone}`}>
            <Sparkles size={24} aria-hidden />
          </span>
          <div>
            <span className="tod-section-label">That's a wrap</span>
            <h3>
              {tod.completed_rounds} of {tod.max_rounds} rounds answered
            </h3>
            <p>
              {tod.passes > 0
                ? `${tod.passes} passed or timed out without penalty. `
                : "Nobody passed. "}
              {tod.format === "custom" ? "Your written prompts and answers" : "The prompts and answers"}{" "}
              were erased when the game ended.
            </p>
          </div>
        </div>
        <div className="tod-recap-grid">
          <span className="tod-recap-card">
            <strong>{tod.completed_rounds}</strong>
            <span>answered</span>
          </span>
          <span className="tod-recap-card">
            <strong>{tod.passes}</strong>
            <span>passed</span>
          </span>
          <span className="tod-recap-card">
            <strong>{tod.max_rounds}</strong>
            <span>rounds</span>
          </span>
        </div>
        <p className="tod-history-foot">
          Counts only. No transcript, prompts, answers, rating change, or Spark
          is kept from this game.
        </p>
      </div>
    );
  } else {
    body = (
      <div className={`tod-play tod-tone-${tod.tone}`}>
        <div className="tod-meta">
          <span className={`tod-tone-badge tod-tone-${tod.tone}`}>
            <ToneGlyph tone={tod.tone} />
            {todToneLabel(tod.tone)}
          </span>
          <span className="tod-round mono">
            Round {clampRound(tod)} / {tod.max_rounds}
          </span>
          <TodProgress tod={tod} />
          {status === "active" ? (
            <GameClock
              deadline={game.turn_deadline_at}
              urgentBelow={tod.phase === "mode_vote" ? 5 : 20}
            />
          ) : null}
        </div>

        {receivedNudge ? (
          <div className="tod-nudge-note" role="status">
            <Sparkles size={14} aria-hidden />
            {partnerName} nudged you. No rush — the cards will wait.
          </div>
        ) : null}

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        {tod.phase === "mode_vote" ? (
          <section className="tod-phase">
            <div className="tod-phase-head">
              <span className="tod-section-label">Five-second vote</span>
              <h3>How should this game play?</h3>
              <p>
                You both pick once. Matching votes win. A split goes to whoever
                voted first, and no votes fall back to the curated deck.
              </p>
            </div>

            <div className="tod-vote-grid" role="group" aria-label="Game format">
              {(Object.keys(FORMAT_COPY) as TodFormat[]).map((format) => {
                const copy = FORMAT_COPY[format];
                const Icon = copy.icon;
                const selected = myVote?.format === format;
                return (
                  <button
                    key={format}
                    type="button"
                    className={`tod-vote-card${selected ? " is-selected" : ""}`}
                    aria-pressed={selected}
                    disabled={Boolean(myVote) || Boolean(pending)}
                    onClick={() =>
                      run(`vote-${format}`, () => onVoteFormat(game.game_id, format))
                    }
                  >
                    <span className="tod-vote-icon">
                      <Icon size={18} aria-hidden />
                    </span>
                    <span className="tod-vote-kicker mono">{copy.kicker}</span>
                    <strong>{copy.label}</strong>
                    <span className="tod-vote-copy">{copy.text}</span>
                    <span className="tod-vote-check" aria-hidden>
                      {selected ? <Check size={14} /> : null}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="tod-vote-status" aria-live="polite">
              <span className={myVote ? "is-in" : ""}>
                <Lock size={12} aria-hidden />
                You: {myVote ? FORMAT_COPY[myVote.format].label : "waiting"}
              </span>
              <span className={theirVote ? "is-in" : ""}>
                {partnerName}:{" "}
                {theirVote ? FORMAT_COPY[theirVote.format].label : "waiting"}
              </span>
            </div>

            <p className="tod-tip">
              Curated keeps the writing pressure off. Custom means the giver
              writes every prompt. Either way, answers stay in this panel.
            </p>
          </section>
        ) : null}

        {tod.phase === "choosing" ? (
          isTaker ? (
            <section className="tod-phase">
              <div className="tod-phase-head">
                <span className="tod-section-label">Your turn to choose</span>
                <h3>Truth or dare?</h3>
                <p>
                  Pick one. {partnerName} sees your choice and then deals the card
                  or writes the prompt for it. Your answer comes back here.
                </p>
              </div>

              <div className="tod-choice-grid">
                <button
                  type="button"
                  aria-label="Choose truth"
                  className="tod-choice is-truth"
                  disabled={Boolean(pending)}
                  onClick={() =>
                    run("truth", () => onDraw(game.game_id, "truth"))
                  }
                >
                  <span className="tod-choice-glyph" aria-hidden>
                    T
                  </span>
                  <span className="tod-choice-copy">
                    <span className="tod-choice-kicker mono">Truth</span>
                    <span className="tod-choice-title">Ask me anything</span>
                    <span className="tod-choice-text">
                      {MODE_COPY[tod.tone].truth}
                    </span>
                  </span>
                  <ArrowRight size={16} aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label="Choose dare"
                  className="tod-choice is-dare"
                  disabled={Boolean(pending)}
                  onClick={() => run("dare", () => onDraw(game.game_id, "dare"))}
                >
                  <span className="tod-choice-glyph" aria-hidden>
                    D
                  </span>
                  <span className="tod-choice-copy">
                    <span className="tod-choice-kicker mono">Dare</span>
                    <span className="tod-choice-title">Make it interesting</span>
                    <span className="tod-choice-text">
                      {MODE_COPY[tod.tone].dare}
                    </span>
                  </span>
                  <ArrowRight size={16} aria-hidden />
                </button>
              </div>

              <p className="tod-tip">
                Your choice is final for this round. {partnerName} gets the next
                one.
              </p>
            </section>
          ) : (
            <section className="tod-phase tod-phase-wait">
              <div className="tod-phase-head">
                <span className="tod-section-label">Their move</span>
                <h3>{partnerName} is choosing truth or dare</h3>
                <p>
                  You'll see the choice here, then you deal the card or write the
                  prompt. The chat underneath stays untouched.
                </p>
              </div>
              <FaceDownCards mode={null} partnerName={partnerName} choosing />
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => onNudge(game.game_id)}
                />
              </div>
            </section>
          )
        ) : null}

        {tod.phase === "giving" ? (
          isGiver ? (
            <section className="tod-phase">
              <div className="tod-phase-head">
                <span className="tod-section-label">Your turn to give</span>
                <h3>
                  {tod.round_mode === "dare"
                    ? `Give ${partnerName} a dare`
                    : `Ask ${partnerName} a truth`}
                </h3>
                <p>
                  {tod.format === "curated"
                    ? "Pick one of the three cards from the deck. Only the card you send is shared."
                    : "Write a short prompt. Your words stay inside this panel and are erased at the end."}
                </p>
              </div>

              {tod.round_mode ? (
                <div className="tod-prompt-top">
                  <ModeBadge mode={tod.round_mode} />
                  <span className="tod-prompt-source mono">
                    {partnerName} chose {tod.round_mode}
                  </span>
                </div>
              ) : null}

              {tod.format === "curated" && tod.options.length > 0 ? (
                <div className="tod-option-list">
                  {tod.options.map((option, index) => (
                    <button
                      key={option.id}
                      type="button"
                      className="tod-option"
                      disabled={Boolean(pending)}
                      onClick={() =>
                        run(`choose-${option.id}`, () =>
                          onChoose(game.game_id, { promptId: option.id }),
                        )
                      }
                    >
                      <span className="tod-option-index mono">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="tod-option-text">{option.text}</span>
                      <span className="tod-option-pick">
                        <Check size={14} aria-hidden />
                      </span>
                    </button>
                  ))}
                </div>
              ) : null}

              {tod.format === "custom" && tod.round_mode ? (
                <div className="tod-custom-form">
                  <label htmlFor="tod-custom-prompt">
                    Your {tod.round_mode === "dare" ? "dare" : "truth"} for{" "}
                    {partnerName}
                  </label>
                  <textarea
                    id="tod-custom-prompt"
                    rows={3}
                    maxLength={MAX_CUSTOM_CHARS}
                    value={customText}
                    placeholder={
                      tod.round_mode === "dare"
                        ? `Something ${partnerName} can do right here in chat…`
                        : `A question you'd actually like to ask…`
                    }
                    onChange={(event) => setCustomText(event.target.value)}
                  />
                  <div className="tod-custom-actions">
                    <span className="tod-custom-count mono">
                      {customText.length}/{MAX_CUSTOM_CHARS}
                    </span>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={!customText.trim() || Boolean(pending)}
                      onClick={() =>
                        run("custom", () =>
                          onChoose(game.game_id, { customText: customText.trim() }),
                        )
                      }
                    >
                      <Send size={14} aria-hidden />
                      Send prompt
                    </button>
                  </div>
                  <p className="tod-custom-note">
                    Keep it kind and inside the chat — no links, handles, or
                    contact details.
                  </p>
                </div>
              ) : null}
            </section>
          ) : (
            <section className="tod-phase tod-phase-wait">
              <div className="tod-phase-head">
                <span className="tod-section-label">Their move</span>
                <h3>
                  {partnerName} is preparing your{" "}
                  {tod.round_mode ?? "prompt"}
                </h3>
                <p>
                  You chose {tod.round_mode ?? "a kind"}. They are{" "}
                  {tod.format === "curated"
                    ? "picking a card."
                    : "writing the prompt."}{" "}
                  It lands here, not in the chat.
                </p>
              </div>
              <FaceDownCards mode={tod.round_mode} partnerName={partnerName} />
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => onNudge(game.game_id)}
                />
              </div>
            </section>
          )
        ) : null}

        {tod.phase === "answering" && tod.prompt ? (
          <section className="tod-phase">
            <div className="tod-phase-head">
              <span className="tod-section-label">
                {isTaker ? "Your turn" : "Their turn"}
              </span>
              <h3>
                {isTaker
                  ? "Answer here, in the panel"
                  : `${partnerName} is answering`}
              </h3>
              <p>
                {isTaker
                  ? "Type your answer below. Nothing is posted to the conversation, and the round closes when you send it."
                  : "The answer stays in this panel. The chat underneath is untouched."}
              </p>
            </div>

            <div className={`tod-prompt-card is-${tod.prompt.mode}`}>
              <div className="tod-prompt-top">
                <ModeBadge mode={tod.prompt.mode} />
                <span className="tod-prompt-source mono">
                  {tod.prompt.source === "custom" ? "their prompt" : "from the deck"}
                </span>
              </div>
              <p>“{tod.prompt.text}”</p>
              <span className="tod-prompt-round mono">
                Round {clampRound(tod)} of {tod.max_rounds}
              </span>
            </div>

            {isTaker ? (
              <form
                className="tod-answer-form"
                onSubmit={(event: FormEvent) => {
                  event.preventDefault();
                  if (!answerText.trim() || pending) return;
                  run("answer", () => onAnswer(game.game_id, answerText.trim()));
                }}
              >
                <label htmlFor="tod-answer">Your answer</label>
                <textarea
                  id="tod-answer"
                  rows={4}
                  maxLength={MAX_ANSWER_CHARS}
                  value={answerText}
                  placeholder={`Answer ${partnerName} here…`}
                  onChange={(event) => setAnswerText(event.target.value)}
                />
                <div className="tod-custom-actions">
                  <span className="tod-custom-count mono">
                    {answerText.length}/{MAX_ANSWER_CHARS}
                  </span>
                  <button
                    type="button"
                    className="text-button"
                    disabled={Boolean(pending)}
                    onClick={() => run("pass", () => onPass(game.game_id))}
                  >
                    Pass quietly
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={!answerText.trim() || Boolean(pending)}
                  >
                    <Send size={14} aria-hidden />
                    Send answer
                  </button>
                </div>
                <p className="tod-custom-note">
                  No links, handles, or contact details. Pass is private and
                  penalty-free.
                </p>
              </form>
            ) : (
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => onNudge(game.game_id)}
                />
              </div>
            )}
          </section>
        ) : null}

        <HistoryList
          history={tod.history}
          selfId={selfId}
          partnerName={partnerName}
        />

        <p className="tod-footnote">
          <Dices size={12} aria-hidden />
          Both people take turns choosing and giving. Rounds auto-close if they
          run long.
        </p>
      </div>
    );
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`Truth or Dare with ${partnerName}`}
      footer={footer}
    >
      {body}
    </Modal>
  );
}
