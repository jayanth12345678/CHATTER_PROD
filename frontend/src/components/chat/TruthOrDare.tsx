import {
  ArrowRight,
  Check,
  Dices,
  Flame,
  HeartHandshake,
  HelpCircle,
  Laugh,
  Moon,
  RefreshCw,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type {
  GameNudge,
  GameResultPayload,
  GameView,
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
  done: "Answered",
  passed: "Passed",
  timeout: "Time ran out",
};

const MAX_CUSTOM_CHARS = 180;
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

function toneInviteLine(tone: TodTone): string {
  return TOD_TONES.find((item) => item.id === tone)?.hint ?? "A little of everything";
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
            {partnerName} gets the first choice. Passing is always okay.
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
        Three decks, one conversation. Pick the temperature and the cards stay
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
        Curated prompts by default, with room for a short prompt of your own. No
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
          : `is picking a ${mode ?? "card"}…`}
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
      <span className="tod-section-label">How it went</span>
      <ol>
        {history.map((entry, index) => (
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
                <span className="tod-history-actor">
                  {entry.status === "timeout"
                    ? "the timer moved it on"
                    : entry.actor_session_id === selfId
                      ? "you"
                      : partnerName}
                </span>
              </span>
              <span className="tod-history-text">“{entry.text}”</span>
            </span>
          </li>
        ))}
      </ol>
      <p className="tod-history-foot">
        Every round is a little more conversation with {partnerName}.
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
        return "The game closed, but the conversation is still here.";
      case "timeout":
        return "The game timed out. Nothing was lost.";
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
  onDraw,
  onChoose,
  onDone,
  onPass,
  onAccept,
  onDecline,
  onLeave,
  onNudge,
  onPlayAgain,
  onAnswerInChat,
  onClose,
}: {
  open: boolean;
  game: GameView | null;
  result: GameResultPayload | null;
  selfId: string | null;
  partnerName: string;
  error: string | null;
  nudge: GameNudge | null;
  onDraw: (gameId: string, mode: TodMode) => boolean;
  onChoose: (gameId: string, choice: TodChoice) => boolean;
  onDone: (gameId: string) => boolean;
  onPass: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onNudge: (gameId: string) => boolean;
  onPlayAgain: (tone: TodTone) => boolean;
  onAnswerInChat: () => void;
  onClose: () => void;
}) {
  const tod = game?.game === "truth_or_dare" ? game.truth_or_dare ?? null : null;
  const [customOpen, setCustomOpen] = useState(false);
  const [customText, setCustomText] = useState("");
  const [pending, setPending] = useState<string | null>(null);

  useEffect(() => {
    setCustomOpen(false);
    setCustomText("");
  }, [tod?.round, tod?.mode, tod?.phase, game?.game_id]);

  useEffect(() => {
    setPending(null);
  }, [tod?.phase, tod?.round, tod?.options, game?.status, error]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const finished =
    status === "completed" || status === "declined" || status === "abandoned";
  const myRole =
    tod?.chooser_session_id === selfId
      ? "chooser"
      : tod?.responder_session_id === selfId
        ? "responder"
        : null;
  const receivedNudge =
    nudge?.gameId === game.game_id && nudge.bySessionId !== selfId;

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
          Passing is always allowed. Report and block stay in the chat menu.
        </span>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            if (onLeave(game.game_id)) onClose();
          }}
        >
          Leave game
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
            ? `You picked a ${todToneLabel(tod.tone).toLowerCase()} deck. ${partnerName} gets the first choice once they accept.`
            : `${partnerName} picked a ${todToneLabel(tod.tone).toLowerCase()} deck. You get the first choice — truth or dare.`}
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
        <p className="tod-invite-note">{toneInviteLine(tod.tone)}.</p>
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
                ? `${tod.passes} passed without penalty. `
                : "Nobody passed. "}
              No score, no winner — just a better conversation.
            </p>
          </div>
        </div>
        <HistoryList
          history={tod.history}
          selfId={selfId}
          partnerName={partnerName}
        />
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
            <GameClock deadline={game.turn_deadline_at} />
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

        {tod.phase === "choosing" ? (
          myRole === "chooser" ? (
            <section className="tod-phase">
              <div className="tod-phase-head">
                <span className="tod-section-label">Your move</span>
                <h3>Truth or dare?</h3>
                <p>
                  Pick a lane. The server deals three cards from the{" "}
                  {todToneLabel(tod.tone).toLowerCase()} deck.
                </p>
              </div>
              <div className="tod-choice-grid">
                <button
                  type="button"
                  className="tod-choice is-truth"
                  disabled={Boolean(pending)}
                  onClick={() => run("truth", () => onDraw(game.game_id, "truth"))}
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
                Tip: a dare here is always something you can do from the chat.
                Nothing requires a photo, a call, or leaving the app.
              </p>
            </section>
          ) : (
            <section className="tod-phase tod-phase-wait">
              <div className="tod-phase-head">
                <span className="tod-section-label">Their move</span>
                <h3>{partnerName} is choosing</h3>
                <p>Truth or dare. You'll see the cards as soon as they pick.</p>
              </div>
              <FaceDownCards mode={null} partnerName={partnerName} choosing />
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => run("nudge", () => onNudge(game.game_id))}
                />
              </div>
            </section>
          )
        ) : null}

        {tod.phase === "picking" ? (
          myRole === "chooser" ? (
            <section className="tod-phase">
              <div className="tod-phase-head">
                <span className="tod-section-label">The table</span>
                <h3>
                  Pick a {tod.mode === "dare" ? "dare" : "truth"} card
                </h3>
                <p>
                  Switch decks any time. Three cards are dealt; only the one you
                  lock in is shared.
                </p>
              </div>

              <div
                className="tod-mode-switch"
                role="group"
                aria-label="Card type"
              >
                <button
                  type="button"
                  aria-pressed={tod.mode === "truth"}
                  className={`tod-mode-tab is-truth${
                    tod.mode === "truth" ? " is-active" : ""
                  }`}
                  disabled={Boolean(pending)}
                  onClick={() => run("truth", () => onDraw(game.game_id, "truth"))}
                >
                  <HelpCircle size={14} aria-hidden />
                  Truth
                </button>
                <button
                  type="button"
                  aria-pressed={tod.mode === "dare"}
                  className={`tod-mode-tab is-dare${
                    tod.mode === "dare" ? " is-active" : ""
                  }`}
                  disabled={Boolean(pending)}
                  onClick={() => run("dare", () => onDraw(game.game_id, "dare"))}
                >
                  <Flame size={14} aria-hidden />
                  Dare
                </button>
              </div>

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

              <div className="tod-custom">
                {!customOpen ? (
                  <button
                    type="button"
                    className="tod-custom-toggle"
                    onClick={() => setCustomOpen(true)}
                  >
                    <Send size={13} aria-hidden />
                    Or write your own prompt
                  </button>
                ) : (
                  <div className="tod-custom-form">
                    <label htmlFor="tod-custom-prompt">
                      Your own {tod.mode === "dare" ? "dare" : "truth"}
                    </label>
                    <textarea
                      id="tod-custom-prompt"
                      rows={3}
                      maxLength={MAX_CUSTOM_CHARS}
                      value={customText}
                      placeholder={
                        tod.mode === "dare"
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
                        className="text-button"
                        onClick={() => {
                          setCustomOpen(false);
                          setCustomText("");
                        }}
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={!customText.trim() || Boolean(pending)}
                        onClick={() =>
                          run("custom", () =>
                            onChoose(game.game_id, {
                              customText: customText.trim(),
                            }),
                          )
                        }
                      >
                        Use my prompt
                      </button>
                    </div>
                    <p className="tod-custom-note">
                      Keep it kind and inside the chat — no links, handles, or
                      contact details.
                    </p>
                  </div>
                )}
              </div>
            </section>
          ) : (
            <section className="tod-phase tod-phase-wait">
              <div className="tod-phase-head">
                <span className="tod-section-label">The table</span>
                <h3>{partnerName} is picking</h3>
                <p>
                  {tod.mode === "dare" ? "A dare" : "A truth"} is about to land.
                </p>
              </div>
              <FaceDownCards mode={tod.mode} partnerName={partnerName} />
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => run("nudge", () => onNudge(game.game_id))}
                />
              </div>
            </section>
          )
        ) : null}

        {tod.phase === "answering" && tod.prompt ? (
          <section className="tod-phase">
            <div className="tod-phase-head">
              <span className="tod-section-label">
                {myRole === "responder" ? "Your turn" : "Their turn"}
              </span>
              <h3>
                {myRole === "responder"
                  ? "Answer in the chat"
                  : `${partnerName} is answering`}
              </h3>
              <p>
                {myRole === "responder"
                  ? "Type your answer in the conversation below. Then come back and mark it done — or pass, no questions asked."
                  : "The answer lands in the conversation, not in this panel. Jump back in whenever you like."}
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

            {myRole === "responder" ? (
              <div className="tod-answer-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={onAnswerInChat}
                >
                  <Send size={15} aria-hidden />
                  Answer in chat
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={Boolean(pending)}
                  onClick={() => run("done", () => onDone(game.game_id))}
                >
                  <Check size={14} aria-hidden />
                  Mark done
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={Boolean(pending)}
                  onClick={() => run("pass", () => onPass(game.game_id))}
                >
                  Pass quietly
                </button>
              </div>
            ) : (
              <div className="tod-wait-actions">
                <NudgeButton
                  partnerName={partnerName}
                  disabled={Boolean(pending)}
                  onNudge={() => run("nudge", () => onNudge(game.game_id))}
                />
              </div>
            )}

            <div className="tod-answer-foot">
              <span>
                <Check size={12} aria-hidden /> “Done” closes the round and hands
                the deck back.
              </span>
              <span>
                <X size={12} aria-hidden /> “Pass” is private and penalty-free.
              </span>
            </div>
          </section>
        ) : null}

        <p className="tod-footnote">
          <Dices size={12} aria-hidden />
          Both people take turns asking. Rounds auto-close if they run long.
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
