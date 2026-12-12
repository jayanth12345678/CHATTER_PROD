import {
  Check,
  Crown,
  Layers2,
  Lock,
  RefreshCw,
  Sparkles,
  Timer,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type {
  GameResultPayload,
  GameView,
  UnoCard,
  UnoColor,
  UnoHistoryEntry,
  UnoMode,
  UnoView,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const UNO_COLORS: UnoColor[] = ["red", "yellow", "green", "blue"];

const MODE_COPY: Record<
  UnoMode,
  { label: string; kicker: string; text: string; hint: string }
> = {
  basic: {
    label: "Basic",
    kicker: "Classic",
    text: "A +2 or +4 hits right away. They draw and the turn comes back to you.",
    hint: "Fast and simple",
  },
  stacking: {
    label: "Stacking",
    kicker: "Build the pile",
    text: "A +2 answers a +2. A +4 answers either. Take the pile and the last stacker moves again.",
    hint: "A little tactical",
  },
};

const KIND_LABEL: Record<UnoCard["kind"], string> = {
  number: "number",
  skip: "skip",
  reverse: "reverse",
  draw_two: "draw two",
  wild: "wild",
  wild_draw_four: "wild draw four",
};

export function unoModeLabel(mode: UnoMode | null | undefined): string {
  return mode === "stacking" ? "Stacking" : "Basic";
}

function glyph(card: UnoCard): string {
  switch (card.kind) {
    case "number":
      return String(card.value ?? "");
    case "skip":
      return "⊘";
    case "reverse":
      return "⇄";
    case "draw_two":
      return "+2";
    case "wild":
      return "W";
    case "wild_draw_four":
      return "+4";
  }
}

function cornerGlyph(card: UnoCard): string {
  switch (card.kind) {
    case "number":
      return String(card.value ?? "");
    case "skip":
      return "S";
    case "reverse":
      return "⇄";
    case "draw_two":
      return "+2";
    case "wild":
      return "W";
    case "wild_draw_four":
      return "+4";
  }
}

function cardName(card: UnoCard | null): string {
  if (!card) return "a card";
  if (card.kind === "number") {
    return `${card.color ?? ""} ${card.value ?? ""}`.trim();
  }
  if (card.kind === "wild" || card.kind === "wild_draw_four") {
    return KIND_LABEL[card.kind];
  }
  return `${card.color ?? ""} ${KIND_LABEL[card.kind]}`.trim();
}

function historyLine(
  entry: UnoHistoryEntry,
  selfId: string | null,
  partnerName: string,
): string {
  const who = entry.by === selfId ? "You" : partnerName;
  switch (entry.kind) {
    case "play": {
      const chosen =
        entry.card && !entry.card.color && entry.color
          ? ` and chose ${entry.color}`
          : "";
      return `${who} played ${cardName(entry.card)}${chosen}`;
    }
    case "draw":
      return `${who} drew a card`;
    case "draw_pass":
      return `${who} drew and couldn't play it`;
    case "take_draw":
      return `${who} took the pile`;
    case "pass":
      return `${who} kept the drawn card`;
    case "timeout":
      return `${who} ran out of time`;
  }
}

function PlayerBacks({ count }: { count: number }) {
  const shown = Math.min(count, 7);
  return (
    <span className="uno-backs" aria-hidden>
      {Array.from({ length: shown }, (_, index) => (
        <span
          className="uno-back"
          key={index}
          style={{ transform: `rotate(${(index - (shown - 1) / 2) * 5}deg)` }}
        />
      ))}
      {count > shown ? <span className="uno-back-more">+{count - shown}</span> : null}
    </span>
  );
}

function CardFace({
  card,
  activeColor,
  playable = false,
  dimmed = false,
  onClick,
  disabled = false,
  className = "",
  style,
  label,
}: {
  card: UnoCard;
  activeColor?: UnoColor | null;
  playable?: boolean;
  dimmed?: boolean;
  onClick?: () => void;
  disabled?: boolean;
  className?: string;
  style?: React.CSSProperties;
  label: string;
}) {
  const wild = card.kind === "wild" || card.kind === "wild_draw_four";
  const colorClass = card.color ? `is-${card.color}` : "is-wild";
  const kindClass = `is-kind-${card.kind}`;
  const face = (
    <>
      <span className="uno-card-corner is-tl" aria-hidden>
        {cornerGlyph(card)}
      </span>
      {wild ? (
        <span className="uno-card-wheel" aria-hidden>
          <span className="uno-card-wheel-center">{glyph(card)}</span>
        </span>
      ) : (
        <span className="uno-card-oval" aria-hidden>
          <span className="uno-card-glyph">{glyph(card)}</span>
        </span>
      )}
      <span className="uno-card-corner is-br" aria-hidden>
        {cornerGlyph(card)}
      </span>
      {wild && activeColor ? (
        <span className={`uno-card-color-pin is-${activeColor}`} aria-hidden />
      ) : null}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        className={`uno-card ${colorClass} ${kindClass}${
          playable ? " is-playable" : ""
        }${dimmed ? " is-dim" : ""} ${className}`}
        style={style}
        onClick={onClick}
        disabled={disabled}
        aria-label={label}
      >
        {face}
      </button>
    );
  }

  return (
    <span
      className={`uno-card ${colorClass} ${kindClass} ${className}`}
      style={style}
      role="img"
      aria-label={label}
    >
      {face}
    </span>
  );
}

export function UnoDialog({
  open,
  game,
  result,
  selfId,
  partnerName,
  error,
  onMode,
  onPlay,
  onDraw,
  onPass,
  onResolveVote,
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
  onMode: (gameId: string, mode: UnoMode) => boolean;
  onPlay: (gameId: string, cardId: string, color?: string) => boolean;
  onDraw: (gameId: string) => boolean;
  onPass: (gameId: string) => boolean;
  onResolveVote: (gameId: string) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onPlayAgain: () => boolean;
  onClose: () => void;
}) {
  const uno: UnoView | null =
    game?.game === "uno" ? game.uno ?? null : null;
  const [pending, setPending] = useState<string | null>(null);
  const [wildCard, setWildCard] = useState<UnoCard | null>(null);
  const resolveVoteRef = useRef(onResolveVote);

  useEffect(() => {
    resolveVoteRef.current = onResolveVote;
  }, [onResolveVote]);

  useEffect(() => {
    setPending(null);
    setWildCard(null);
  }, [game?.game_id]);

  useEffect(() => {
    setPending(null);
  }, [
    uno?.phase,
    uno?.turn_session_id,
    uno?.top_card?.id,
    uno?.hand_count,
    uno?.votes.length,
    game?.status,
    error,
  ]);

  useEffect(() => {
    setWildCard(null);
  }, [uno?.phase, uno?.turn_session_id]);

  // The server owns the ten-second vote deadline. A single safe resolve at the
  // deadline keeps both clients moving even if the sweep is a minute away.
  useEffect(() => {
    if (
      !game ||
      game.status !== "active" ||
      uno?.phase !== "mode_vote" ||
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
  }, [game?.game_id, game?.status, game?.turn_deadline_at, uno?.phase]);

  if (!open || !game) return null;

  const status = game.status;
  const isInvite = status === "invited";
  const isHost = game.host_session_id === selfId;
  const unoComplete = uno?.phase === "complete";
  // A win or a timeout ends with a real recap. Leaving mid-hand keeps the
  // quieter "nothing lost" copy instead of implying that someone won.
  const finishedWithRecap =
    unoComplete &&
    (status === "won" ||
      status === "completed" ||
      uno?.end_reason === "timeout" ||
      Boolean(uno?.winner_session_id));
  const closed =
    (status === "declined" || status === "abandoned") && !finishedWithRecap;
  const complete =
    finishedWithRecap ||
    status === "won" ||
    status === "draw" ||
    status === "completed";
  const myTurn = Boolean(selfId && uno?.turn_session_id === selfId);
  const myVote = uno?.votes.find((vote) => vote.session_id === selfId) ?? null;
  const theirVote =
    uno?.votes.find((vote) => vote.session_id !== selfId) ?? null;
  const opponentId =
    selfId && game.host_session_id === selfId
      ? game.guest_session_id
      : game.host_session_id;
  const myCardsLeft = uno && selfId ? uno.cards_left[selfId] ?? 0 : 0;
  const theirCardsLeft = uno ? uno.cards_left[opponentId] ?? 0 : 0;
  const winnerIsMe = Boolean(uno?.winner_session_id === selfId);

  const run = (label: string, action: () => boolean) => {
    if (pending) return false;
    setPending(label);
    const sent = action();
    // A closed socket returns false. Do not leave the panel spinning forever.
    if (!sent) setPending(null);
    return sent;
  };

  let footer: ReactNode;
  if (isInvite) {
    footer = isHost ? (
      <>
        <span className="modal-foot-note">
          Waiting for {partnerName} to accept. The chat stays exactly as it is.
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
          {partnerName} invited you · 108 cards · first to zero wins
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
  } else if (closed) {
    footer = (
      <>
        <span className="modal-foot-note">
          The chat is untouched. Start another game whenever you like.
        </span>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </>
    );
  } else if (complete && uno) {
    footer = (
      <>
        <span className="modal-foot-note">
          Hands and the play log were erased when the table closed.
        </span>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={Boolean(pending)}
          onClick={() => run("again", () => onPlayAgain())}
        >
          <RefreshCw size={14} aria-hidden />
          Play again
        </button>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </>
    );
  } else if (!uno) {
    footer = (
      <button type="button" className="btn btn-sm" onClick={onClose}>
        Close
      </button>
    );
  } else {
    footer = (
      <>
        <span className="modal-foot-note">
          Report and block stay in the chat menu. Ending the table is always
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

  let body: ReactNode;

  if (closed) {
    body = (
      <div className="uno-closed-body">
        <span className="uno-closed-mark" aria-hidden>
          <X size={22} />
        </span>
        <h3>Nothing lost.</h3>
        <p>
          {status === "declined"
            ? `${partnerName} passed on this one.`
            : result?.reason === "expired"
              ? "The invite expired before it was accepted."
              : "The table closed. The chat is still here."}
        </p>
        <p className="uno-closed-foot">
          Game panels never change your rating or Spark. Start another hand
          whenever you both want.
        </p>
      </div>
    );
  } else if (!uno) {
    body = (
      <p className="uno-empty" role="alert">
        This table couldn't be read. Close it and start a new game.
      </p>
    );
  } else if (isInvite) {
    body = (
      <div className="uno-invite-body">
        <div className="uno-invite-seal" aria-hidden>
          <Layers2 size={26} />
        </div>
        <h3>{isHost ? "Invite on its way." : "You're invited to UNO."}</h3>
        <p>
          {isHost
            ? `Once ${partnerName} accepts, you both get ten seconds to pick Basic or Stacking, then the first seven cards land.`
            : `${partnerName} wants a quick hand. You both vote on Basic or Stacking first, then the first seven cards land. Your cards stay private.`}
        </p>
        <div className="uno-invite-facts">
          <span>
            <Layers2 size={13} aria-hidden />
            108 cards
          </span>
          <span>
            <Sparkles size={13} aria-hidden />
            7 in hand
          </span>
          <span>
            <Timer size={13} aria-hidden />
            60s turns
          </span>
        </div>
        <p className="uno-invite-note">
          Wilds choose a colour. First to empty their hand wins. No stakes, no
          rating change.
        </p>
      </div>
    );
  } else if (complete) {
    const headline =
      uno.winner_session_id === null
        ? "The table timed out."
        : winnerIsMe
          ? "You won."
          : `${partnerName} won.`;
    body = (
      <div className="uno-complete-body">
        <div className="uno-complete-head">
          <span className="uno-complete-seal" aria-hidden>
            <Crown size={24} />
          </span>
          <div>
            <span className="uno-section-label">That's a wrap</span>
            <h3>{headline}</h3>
            <p>
              {uno.end_reason === "timeout"
                ? "Four turns ran long, so the table closed without a winner."
                : `The last card was played in ${unoModeLabel(uno.mode)} mode.`}
            </p>
          </div>
        </div>
        <div className="uno-recap-grid">
          <span className="uno-recap-card">
            <strong>{myCardsLeft}</strong>
            <span>your cards left</span>
          </span>
          <span className="uno-recap-card">
            <strong>{theirCardsLeft}</strong>
            <span>{partnerName}'s cards left</span>
          </span>
          <span className="uno-recap-card">
            <strong>{unoModeLabel(uno.mode)}</strong>
            <span>mode</span>
          </span>
        </div>
        <p className="uno-history-foot">
          Counts only. Both hands and the play log were erased when the table
          closed.
        </p>
      </div>
    );
  } else if (uno.phase === "mode_vote") {
    body = (
      <div className="uno-vote">
        <div className="uno-vote-head">
          <div className="uno-vote-top">
            <span className="uno-section-label">Ten-second vote</span>
            {status === "active" ? (
              <GameClock deadline={game.turn_deadline_at} urgentBelow={5} />
            ) : null}
          </div>
          <h3>How should this table play?</h3>
          <p>
            You both pick once. Matching votes win. A split goes to whoever
            voted first. No votes fall back to Basic.
          </p>
        </div>

        <div className="uno-vote-grid" role="group" aria-label="UNO mode">
          {(Object.keys(MODE_COPY) as UnoMode[]).map((mode) => {
            const copy = MODE_COPY[mode];
            const selected = myVote?.mode === mode;
            return (
              <button
                key={mode}
                type="button"
                className={`uno-vote-card${selected ? " is-selected" : ""}`}
                aria-pressed={selected}
                disabled={Boolean(myVote) || Boolean(pending)}
                onClick={() =>
                  run(`vote-${mode}`, () => onMode(game.game_id, mode))
                }
              >
                <span className="uno-vote-icon" aria-hidden>
                  {mode === "stacking" ? <Layers2 size={18} /> : <Sparkles size={18} />}
                </span>
                <span className="uno-vote-kicker mono">{copy.kicker}</span>
                <strong>{copy.label}</strong>
                <span className="uno-vote-copy">{copy.text}</span>
                <span className="uno-vote-hint">{copy.hint}</span>
                <span className="uno-vote-check" aria-hidden>
                  {selected ? <Check size={14} /> : null}
                </span>
              </button>
            );
          })}
        </div>

        <div className="uno-vote-status" aria-live="polite">
          <span className={myVote ? "is-in" : ""}>
            <Lock size={12} aria-hidden />
            You: {myVote ? unoModeLabel(myVote.mode) : "waiting"}
          </span>
          <span className={theirVote ? "is-in" : ""}>
            {partnerName}: {theirVote ? unoModeLabel(theirVote.mode) : "waiting"}
          </span>
        </div>

        <p className="uno-tip">
          Basic is the quick classic. Stacking lets +2 and +4 build a pile the
          other person has to answer or take.
        </p>
      </div>
    );
  } else {
    const top = uno.top_card;
    const playable = new Set(uno.playable_card_ids);
    const mustPlayDrawn = uno.drawn_card_id;
    const stackPending = uno.pending_draw > 0;
    const lastTwo = uno.history.slice(-2);

    body = (
      <div className="uno-play">
        <div className="uno-meta">
          <span className="uno-mode-badge">
            <Layers2 size={13} aria-hidden />
            {unoModeLabel(uno.mode)}
          </span>
          <span
            className={`uno-turn-pill${myTurn ? " is-mine" : ""}`}
            aria-live="polite"
          >
            {myTurn ? "Your turn" : `${partnerName}'s turn`}
          </span>
          {status === "active" ? (
            <GameClock deadline={game.turn_deadline_at} urgentBelow={10} />
          ) : null}
          {myCardsLeft === 1 ? (
            <span className="uno-solo-pill">UNO · one card</span>
          ) : null}
        </div>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <div className="uno-opponent">
          <div className="uno-seat">
            <span className="uno-seat-name">{partnerName}</span>
            <span className="uno-seat-count">
              {theirCardsLeft} {theirCardsLeft === 1 ? "card" : "cards"}
              {theirCardsLeft === 1 ? " · UNO" : ""}
            </span>
          </div>
          <PlayerBacks count={theirCardsLeft} />
          {!myTurn && status === "active" ? (
            <span className="uno-turn-note">their move</span>
          ) : null}
        </div>

        <div className="uno-table">
          <button
            type="button"
            className={`uno-pile uno-draw${uno.can_draw ? " is-ready" : ""}`}
            onClick={() => run("draw", () => onDraw(game.game_id))}
            disabled={!uno.can_draw || Boolean(pending)}
            aria-label={`Draw a card. ${uno.draw_pile_count} cards left in the pile.`}
          >
            <span className="uno-draw-stack" aria-hidden>
              <span />
              <span />
              <span />
              <span className="uno-draw-face">DRAW</span>
            </span>
            <span className="uno-pile-label">
              Draw · {uno.draw_pile_count}
            </span>
          </button>

          <div className="uno-discard-slot">
            {top ? (
              <CardFace
                key={top.id}
                card={top}
                activeColor={uno.active_color}
                className={`uno-discard is-${uno.active_color ?? "wild"}`}
                label={`Top card: ${cardName(top)}${
                  uno.active_color ? `. Colour in play: ${uno.active_color}` : ""
                }`}
              />
            ) : (
              <span className="uno-discard-empty" aria-hidden />
            )}
            {uno.active_color ? (
              <span className={`uno-active-chip is-${uno.active_color}`}>
                {uno.active_color}
              </span>
            ) : null}
          </div>

        </div>

        {lastTwo.length > 0 ? (
          <div className="uno-last" aria-live="polite">
            {lastTwo.slice(-1).map((entry, index) => (
              <span key={`${uno.top_card?.id ?? "top"}-${index}`}>
                {historyLine(entry, selfId, partnerName)}
              </span>
            ))}
          </div>
        ) : null}

        {wildCard ? (
          <div className="uno-color-ask" role="group" aria-label="Choose a colour">
            <span className="uno-color-title">
              Choose a colour for {cardName(wildCard)}
            </span>
            <div className="uno-color-grid">
              {UNO_COLORS.map((color) => (
                <button
                  key={color}
                  type="button"
                  className={`uno-color-swatch is-${color}`}
                  aria-label={`Choose ${color}`}
                  disabled={Boolean(pending)}
                  onClick={() => {
                    if (run(`color-${color}`, () =>
                      onPlay(game.game_id, wildCard.id, color),
                    )) {
                      setWildCard(null);
                    }
                  }}
                >
                  <span>{color}</span>
                </button>
              ))}
            </div>
            <button
              type="button"
              className="text-button"
              disabled={Boolean(pending)}
              onClick={() => setWildCard(null)}
            >
              Cancel
            </button>
          </div>
        ) : (
          <div
            className={`uno-action-bar${stackPending ? " is-stack" : ""}`}
            role={stackPending ? "status" : undefined}
          >
            {mustPlayDrawn ? (
              <>
                <span className="uno-hint">
                  You drew a playable card. Play it or keep it.
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={Boolean(pending)}
                  onClick={() => run("pass", () => onPass(game.game_id))}
                >
                  Keep card & pass
                </button>
              </>
            ) : stackPending && myTurn ? (
              <>
                <span className="uno-hint">
                  <strong>+{uno.pending_draw} on the pile</strong> — stack a
                  draw card, or take it.
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={Boolean(pending)}
                  onClick={() => run("take", () => onDraw(game.game_id))}
                >
                  Take the pile
                </button>
              </>
            ) : myTurn ? (
              <>
                <span className="uno-hint">
                  {uno.playable_card_ids.length > 0
                    ? "Pick a glowing card, or draw if you'd rather pass."
                    : "No playable card. Draw one to keep the turn moving."}
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={!uno.can_draw || Boolean(pending)}
                  onClick={() => run("draw", () => onDraw(game.game_id))}
                >
                  Draw a card
                </button>
              </>
            ) : (
              <span className="uno-hint">
                {stackPending ? (
                  <>
                    <strong>+{uno.pending_draw} on the pile.</strong>{" "}
                  </>
                ) : null}
                {partnerName} is choosing. Your hand stays private.
              </span>
            )}
          </div>
        )}

        <div className="uno-hand-wrap">
          <div className="uno-hand-label">
            <span>
              Your hand · {uno.hand_count}{" "}
              {uno.hand_count === 1 ? "card" : "cards"}
            </span>
            {myCardsLeft === 1 ? <span className="uno-solo-inline">UNO!</span> : null}
          </div>
          <div className="uno-hand" role="group" aria-label="Your hand">
            {uno.hand.map((card, index) => {
              const canPlay = playable.has(card.id);
              const isWild =
                card.kind === "wild" || card.kind === "wild_draw_four";
              return (
                <CardFace
                  key={card.id}
                  card={card}
                  playable={canPlay}
                  dimmed={!canPlay}
                  className="uno-hand-card"
                  style={{ zIndex: index, animationDelay: `${index * 18}ms` }}
                  disabled={!canPlay || Boolean(pending)}
                  label={
                    canPlay
                      ? `Play ${cardName(card)}`
                      : `${cardName(card)} (not playable)`
                  }
                  onClick={() => {
                    if (!canPlay || pending) return;
                    if (isWild) {
                      setWildCard(card);
                      return;
                    }
                    run(`play-${card.id}`, () =>
                      onPlay(game.game_id, card.id),
                    );
                  }}
                />
              );
            })}
            {uno.hand.length === 0 && mustPlayDrawn === null ? (
              <span className="uno-hand-empty">No cards. The table is closing.</span>
            ) : null}
          </div>
        </div>
      </div>
    );
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="In-chat game"
      title={`UNO with ${partnerName}`}
      size="lg"
      footer={footer}
    >
      {body}
    </Modal>
  );
}
