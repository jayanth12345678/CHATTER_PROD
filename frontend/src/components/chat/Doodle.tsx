import {
  ArrowRight,
  Check,
  Clock3,
  Eraser,
  Eye,
  Lightbulb,
  Paintbrush,
  Palette,
  RotateCcw,
  Send,
  Sparkles,
  Undo2,
  Users,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type FormEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import type {
  DoodleLiveEvent,
  DoodleRound,
  DoodleStroke,
  DoodleStrokeInput,
  DoodleTool,
  DoodleWordEvent,
  GameResultPayload,
  GameView,
  GuessTheDrawingView,
} from "../../lib/types";
import { Modal } from "../Modal";
import { GameClock } from "./GameClock";

const PAPER = "#fbf6e8";
const PALETTE = [
  { value: "#17160f", name: "Ink" },
  { value: "#e0533d", name: "Cherry" },
  { value: "#e8a200", name: "Marigold" },
  { value: "#1f8a5b", name: "Forest" },
  { value: "#2d63ff", name: "Cobalt" },
  { value: "#7c4dff", name: "Grape" },
  { value: "#d63384", name: "Berry" },
];
const WIDTHS = [
  { value: 4, name: "Thin" },
  { value: 10, name: "Medium" },
  { value: 20, name: "Bold" },
];
const MAX_GUESS = 40;

interface DoodleDialogProps {
  open: boolean;
  game: GameView | null;
  result: GameResultPayload | null;
  selfId: string | null;
  partnerName: string;
  error: string | null;
  chunks: DoodleLiveEvent[];
  strokes: DoodleStroke[];
  wordEvent: DoodleWordEvent | null;
  onLive: (
    gameId: string,
    round: number,
    stroke: DoodleStrokeInput,
    seq: number,
  ) => boolean;
  onStroke: (
    gameId: string,
    round: number,
    stroke: DoodleStrokeInput,
  ) => boolean;
  onUndo: (gameId: string, round: number) => boolean;
  onClear: (gameId: string, round: number) => boolean;
  onGuess: (gameId: string, round: number, text: string) => boolean;
  onSkip: (gameId: string, round: number) => boolean;
  onNext: (gameId: string, round: number) => boolean;
  onPeek: (gameId: string, round: number) => boolean;
  onAccept: (gameId: string) => boolean;
  onDecline: (gameId: string) => boolean;
  onLeave: (gameId: string) => boolean;
  onInvite: () => boolean;
  onClose: () => void;
}

function normalizeGuess(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function scoresFor(view: GuessTheDrawingView, game: GameView, selfId: string | null) {
  const selfIsHost = game.host_session_id === selfId;
  return {
    mine: selfIsHost ? view.host_score : view.guest_score,
    theirs: selfIsHost ? view.guest_score : view.host_score,
  };
}

/** Fold transient chunks into preview strokes for the guesser's canvas. */
function liveStrokes(
  view: GuessTheDrawingView,
  chunks: DoodleLiveEvent[],
  committed: DoodleStroke[],
  selfId: string | null,
): DoodleStroke[] {
  const known = new Set(committed.map((stroke) => stroke.id));
  const folded = new Map<
    number,
    { color: string; width: number; tool: DoodleTool; points: [number, number][] }
  >();
  for (const chunk of chunks) {
    if (chunk.round !== view.round) continue;
    if (chunk.author_session_id === selfId) continue;
    if (known.has(chunk.stroke_id)) continue;
    let entry = folded.get(chunk.stroke_id);
    if (!entry) {
      entry = {
        color: chunk.color,
        width: chunk.width,
        tool: chunk.tool,
        points: [],
      };
      folded.set(chunk.stroke_id, entry);
    }
    for (const point of chunk.points) {
      const last = entry.points[entry.points.length - 1];
      if (!last || last[0] !== point[0] || last[1] !== point[1]) {
        entry.points.push(point);
      }
    }
  }
  return [...folded.entries()].map(([id, stroke]) => ({ id, ...stroke }));
}

function paintStroke(
  ctx: CanvasRenderingContext2D,
  stroke: DoodleStroke,
  width: number,
  height: number,
) {
  const points = stroke.points;
  if (points.length === 0) return;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.lineWidth = Math.max(1.5, stroke.width * (width / 640));
  const color = stroke.tool === "eraser" ? PAPER : stroke.color;
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  const at = (index: number): [number, number] => [
    (points[index][0] / 1000) * width,
    (points[index][1] / 1000) * height,
  ];
  const [firstX, firstY] = at(0);
  if (points.length === 1) {
    ctx.beginPath();
    ctx.arc(firstX, firstY, ctx.lineWidth / 2, 0, Math.PI * 2);
    ctx.fill();
    return;
  }
  ctx.beginPath();
  ctx.moveTo(firstX, firstY);
  for (let index = 1; index < points.length - 1; index += 1) {
    const [x, y] = at(index);
    const [nextX, nextY] = at(index + 1);
    ctx.quadraticCurveTo(x, y, (x + nextX) / 2, (y + nextY) / 2);
  }
  const [lastX, lastY] = at(points.length - 1);
  ctx.lineTo(lastX, lastY);
  ctx.stroke();
}

/**
 * The shared canvas. The artist's stroke is painted locally and mirrored to
 * the partner as transient chunks; the server's committed stroke is the only
 * durable copy, so a reconnect replays completed lines, never a half one.
 */
function DoodleBoard({
  strokes,
  live,
  round,
  disabled,
  note,
  ariaLabel,
  onLive,
  onCommit,
}: {
  strokes: DoodleStroke[];
  live: DoodleStroke[];
  round: number;
  disabled: boolean;
  note: string | null;
  ariaLabel: string;
  onLive: (stroke: DoodleStrokeInput, seq: number) => void;
  onCommit: (stroke: DoodleStrokeInput) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const draftRef = useRef<{
    id: number;
    seq: number;
    color: string;
    width: number;
    tool: DoodleTool;
    points: [number, number][];
    unsent: [number, number][];
    lastSentAt: number;
  } | null>(null);
  const nextIdRef = useRef(1);
  const [pending, setPending] = useState<DoodleStroke | null>(null);
  const [tool, setTool] = useState<DoodleTool>("pen");
  const [color, setColor] = useState(PALETTE[0].value);
  const [width, setWidth] = useState(WIDTHS[1].value);
  const dataRef = useRef({ strokes, live, pending });
  dataRef.current = { strokes, live, pending };

  useEffect(() => {
    setPending(null);
    draftRef.current = null;
  }, [round]);

  useEffect(() => {
    if (!pending) return;
    if (
      strokes.some((stroke) => stroke.id === pending.id) ||
      live.some((stroke) => stroke.id === pending.id)
    ) {
      setPending(null);
    }
  }, [strokes, live, pending]);

  const maxKnownId = Math.max(
    0,
    ...strokes.map((stroke) => stroke.id),
    ...live.map((stroke) => stroke.id),
  );

  const paint = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const backingWidth = Math.round(rect.width * dpr);
    const backingHeight = Math.round(rect.height * dpr);
    if (canvas.width !== backingWidth || canvas.height !== backingHeight) {
      canvas.width = backingWidth;
      canvas.height = backingHeight;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, w, h);

    // A soft dotted grid keeps the paper playful without stealing focus.
    ctx.fillStyle = "rgba(23, 22, 15, 0.055)";
    const gap = 24;
    for (let x = gap / 2; x < w; x += gap) {
      for (let y = gap / 2; y < h; y += gap) {
        ctx.beginPath();
        ctx.arc(x, y, 1, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    for (const stroke of dataRef.current.strokes) {
      paintStroke(ctx, stroke, w, h);
    }
    for (const stroke of dataRef.current.live) {
      paintStroke(ctx, stroke, w, h);
    }
    const draft = draftRef.current;
    if (draft) {
      paintStroke(
        ctx,
        {
          id: draft.id,
          color: draft.color,
          width: draft.width,
          tool: draft.tool,
          points: draft.points,
        },
        w,
        h,
      );
    }
    const pendingStroke = dataRef.current.pending;
    if (pendingStroke) paintStroke(ctx, pendingStroke, w, h);
  }, []);

  useEffect(() => {
    paint();
  }, [paint, strokes, live, pending]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const observer = new ResizeObserver(() => paint());
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [paint]);

  useEffect(() => {
    if (!disabled) return;
    draftRef.current = null;
    paint();
  }, [disabled, paint]);

  const pointFor = (event: {
    clientX: number;
    clientY: number;
  }): [number, number] => {
    const canvas = canvasRef.current;
    if (!canvas) return [0, 0];
    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * 1000;
    const y = ((event.clientY - rect.top) / rect.height) * 1000;
    return [
      Math.max(0, Math.min(1000, Math.round(x))),
      Math.max(0, Math.min(1000, Math.round(y))),
    ];
  };

  const flush = (draft: NonNullable<typeof draftRef.current>) => {
    if (draft.unsent.length === 0) return;
    const points = draft.unsent.splice(0);
    onLive(
      {
        stroke_id: draft.id,
        color: draft.color,
        width: draft.width,
        tool: draft.tool,
        points,
      },
      draft.seq,
    );
    draft.seq += 1;
    draft.lastSentAt = performance.now();
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (disabled || event.button !== 0) return;
    event.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.setPointerCapture(event.pointerId);
    const start = pointFor(event);
    const id = Math.max(maxKnownId, nextIdRef.current) + 1;
    nextIdRef.current = id;
    draftRef.current = {
      id,
      seq: 0,
      color,
      width,
      tool,
      points: [start],
      unsent: [start],
      lastSentAt: performance.now(),
    };
    paint();
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const draft = draftRef.current;
    if (!draft || disabled) return;
    event.preventDefault();
    const native = event.nativeEvent;
    const events =
      typeof native.getCoalescedEvents === "function"
        ? native.getCoalescedEvents()
        : [native];
    for (const pointerEvent of events) {
      const point = pointFor(pointerEvent);
      const last = draft.points[draft.points.length - 1];
      if (last && last[0] === point[0] && last[1] === point[1]) continue;
      draft.points.push(point);
      draft.unsent.push(point);
      if (draft.points.length >= 600) break;
    }
    paint();
    if (performance.now() - draft.lastSentAt >= 45) flush(draft);
  };

  const finishStroke = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const draft = draftRef.current;
    if (!draft) return;
    if (canvasRef.current?.hasPointerCapture(event.pointerId)) {
      canvasRef.current.releasePointerCapture(event.pointerId);
    }
    flush(draft);
    const points =
      draft.points.length === 1
        ? [draft.points[0], draft.points[0]]
        : draft.points.slice(0, 600);
    const stroke: DoodleStroke = {
      id: draft.id,
      color: draft.color,
      width: draft.width,
      tool: draft.tool,
      points,
    };
    draftRef.current = null;
    setPending(stroke);
    onCommit({
      stroke_id: stroke.id,
      color: stroke.color,
      width: stroke.width,
      tool: stroke.tool,
      points: stroke.points,
    });
  };

  return (
    <div className="doodle-board">
      <div
        className="doodle-canvas-wrap"
        data-strokes={strokes.length}
        data-live-strokes={live.length}
      >
        <canvas
          ref={canvasRef}
          className={`doodle-canvas${disabled ? " is-readonly" : ""}`}
          role="img"
          aria-label={ariaLabel}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={finishStroke}
          onPointerCancel={finishStroke}
        />
        {note ? <span className="doodle-note">{note}</span> : null}
        <span className="doodle-canvas-tag" aria-hidden>
          <Paintbrush size={12} /> shared paper
        </span>
      </div>
      {disabled ? null : (
        <div className="doodle-tools" role="toolbar" aria-label="Drawing tools">
          <div className="doodle-tool-group">
            <button
              type="button"
              className={`doodle-tool${tool === "pen" ? " is-on" : ""}`}
              aria-pressed={tool === "pen"}
              onClick={() => setTool("pen")}
            >
              <Paintbrush size={15} aria-hidden /> Pen
            </button>
            <button
              type="button"
              className={`doodle-tool${tool === "eraser" ? " is-on" : ""}`}
              aria-pressed={tool === "eraser"}
              onClick={() => setTool("eraser")}
            >
              <Eraser size={15} aria-hidden /> Eraser
            </button>
          </div>
          <div className="doodle-swatches" role="group" aria-label="Ink color">
            {PALETTE.map((ink) => (
              <button
                key={ink.value}
                type="button"
                className={`doodle-swatch${
                  color === ink.value ? " is-on" : ""
                }`}
                style={{ "--swatch": ink.value } as CSSProperties}
                aria-label={ink.name}
                aria-pressed={color === ink.value}
                disabled={tool === "eraser"}
                onClick={() => {
                  setColor(ink.value);
                  setTool("pen");
                }}
              />
            ))}
          </div>
          <div className="doodle-widths" role="group" aria-label="Line width">
            {WIDTHS.map((line) => (
              <button
                key={line.value}
                type="button"
                className={`doodle-width${width === line.value ? " is-on" : ""}`}
                aria-label={line.name}
                aria-pressed={width === line.value}
                onClick={() => setWidth(line.value)}
              >
                <i style={{ height: Math.max(2, line.value / 2) }} aria-hidden />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function DoodleProgress({ view }: { view: GuessTheDrawingView }) {
  return (
    <span
      className="doodle-progress"
      role="img"
      aria-label={`Round ${Math.min(view.round, view.max_rounds)} of ${
        view.max_rounds
      }`}
    >
      {Array.from({ length: view.max_rounds }, (_, index) => {
        const closed = view.history[index];
        return (
          <i
            key={index}
            className={`doodle-step${
              closed
                ? closed.result === "guessed"
                  ? " is-scored"
                  : " is-missed"
                : ""
            }${
              view.phase !== "complete" && index + 1 === view.round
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

function DoodleHistoryRow({
  entry,
  selfId,
  partnerName,
}: {
  entry: DoodleRound;
  selfId: string | null;
  partnerName: string;
}) {
  const drew = entry.artist_session_id === selfId;
  const solver =
    entry.guessed_by_session_id === selfId ? "you" : partnerName;
  return (
    <li className="doodle-history-row">
      <span className="doodle-history-round mono">
        {String(entry.round).padStart(2, "0")}
      </span>
      <span className="doodle-history-drawer">
        {drew ? "You drew" : `${partnerName} drew`}
        <small>
          {entry.result === "guessed"
            ? `${solver} · ${entry.guesses} ${
                entry.guesses === 1 ? "guess" : "guesses"
              } · ${entry.seconds}s`
            : "nobody got it"}
        </small>
      </span>
      <span
        className={`doodle-history-tag${
          entry.result === "guessed" ? " is-scored" : ""
        }`}
      >
        {entry.result === "guessed" ? (
          <>
            <Check size={11} aria-hidden /> +{entry.points}
          </>
        ) : (
          "missed"
        )}
      </span>
    </li>
  );
}

export function DoodleDialog({
  open,
  game,
  selfId,
  partnerName,
  error,
  chunks,
  strokes,
  wordEvent,
  onLive,
  onStroke,
  onUndo,
  onClear,
  onGuess,
  onSkip,
  onNext,
  onPeek,
  onAccept,
  onDecline,
  onLeave,
  onInvite,
  onClose,
}: DoodleDialogProps) {
  const [guess, setGuess] = useState("");
  const view =
    game?.game === "guess_the_drawing" ? game.guess_the_drawing ?? null : null;
  const artist = Boolean(view && selfId === view.artist_session_id);
  const drawing = view?.phase === "drawing";
  const scores = view && game ? scoresFor(view, game, selfId) : null;
  const targetedWord =
    wordEvent && view && wordEvent.round === view.round ? wordEvent : null;
  const visibleWord = artist ? view?.word ?? targetedWord?.word ?? null : null;
  const isComplete =
    Boolean(view && view.phase === "complete") ||
    game?.status === "won" ||
    game?.status === "draw";

  useEffect(() => {
    setGuess("");
  }, [view?.round]);

  useEffect(() => {
    if (!open) setGuess("");
  }, [open]);

  const commitGuess = (event: FormEvent) => {
    event.preventDefault();
    if (!game || !view || !drawing || artist) return;
    const text = normalizeGuess(guess).slice(0, MAX_GUESS);
    if (!text) return;
    if (onGuess(game.game_id, view.round, text)) setGuess("");
  };

  if (!game || !view) return null;

  const title = "Guess the Drawing";
  const mine = scores?.mine ?? 0;
  const theirs = scores?.theirs ?? 0;

  if (game.status === "invited") {
    const isMine = game.host_session_id === selfId;
    return (
      <Modal
        open={open}
        onClose={onClose}
        title={title}
        eyebrow="A quick game of sketches"
        size="lg"
      >
        <div className="doodle-invite">
          <div className="doodle-invite-art" aria-hidden>
            <svg viewBox="0 0 220 130" role="presentation">
              <path
                d="M28 96c10-42 24-62 42-60 19 2 6 48 22 50 17 2 26-57 44-56 15 1 10 39 24 41 11 2 16-15 24-30"
                fill="none"
                stroke="var(--accent)"
                strokeWidth="5"
                strokeLinecap="round"
              />
              <circle cx="168" cy="36" r="11" fill="var(--gold)" />
              <path
                d="M42 32c9 4 15 11 18 21M62 24c6 7 9 14 9 23"
                fill="none"
                stroke="var(--ink-soft)"
                strokeWidth="3"
                strokeLinecap="round"
              />
            </svg>
          </div>
          <div className="doodle-invite-copy">
            <h3>
              {isMine ? "Your invitation is out." : `${partnerName} has a pen.`}
            </h3>
            <p>
              Four fast rounds. One of you draws a secret word while the other
              guesses. The faster the guess, the more points. Four is plenty.
            </p>
            <ul className="doodle-rule-chips">
              <li>
                <Paintbrush size={13} aria-hidden /> one shared canvas
              </li>
              <li>
                <Sparkles size={13} aria-hidden /> up to 150 a round
              </li>
              <li>
                <Clock3 size={13} aria-hidden /> 60 seconds to draw
              </li>
            </ul>
            {error ? (
              <p className="doodle-error" role="alert">
                {error}
              </p>
            ) : null}
            <div className="doodle-invite-actions">
              {isMine ? (
                <>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => {
                      onLeave(game.game_id);
                      onClose();
                    }}
                  >
                    Cancel invite
                  </button>
                  <span className="doodle-waiting">
                    Waiting for <strong>{partnerName}</strong>…
                  </span>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => {
                      onDecline(game.game_id);
                      onClose();
                    }}
                  >
                    Not now
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => onAccept(game.game_id)}
                  >
                    <Paintbrush size={16} aria-hidden /> Start drawing
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </Modal>
    );
  }

  if (isComplete) {
    const tie = mine === theirs;
    const won = mine > theirs;
    const headline = tie
      ? "A perfectly matched mess."
      : won
        ? "You win the sketchbook."
        : `${partnerName} takes the sketchbook.`;
    return (
      <Modal
        open={open}
        onClose={onClose}
        title={title}
        eyebrow={tie ? "It's a draw" : won ? "You won" : "Round over"}
        size="lg"
      >
        <div className="doodle-recap">
          <div className="doodle-recap-head">
            <span className="doodle-recap-badge" aria-hidden>
              {tie ? <Users size={22} /> : <Sparkles size={22} />}
            </span>
            <div>
              <h3>{headline}</h3>
              <p>
                {view.history.filter((entry) => entry.result === "guessed").length}{" "}
                of {view.max_rounds} rounds guessed. The drawings are gone; the
                bragging rights stay.
              </p>
            </div>
          </div>
          <div className="doodle-final-score">
            <div className="doodle-final-side">
              <span>You</span>
              <strong>{mine}</strong>
            </div>
            <span className="doodle-final-dash" aria-hidden>
              ·
            </span>
            <div className="doodle-final-side is-theirs">
              <span>{partnerName}</span>
              <strong>{theirs}</strong>
            </div>
          </div>
          <section className="doodle-recap-history">
            <header>
              <span>Round by round</span>
              <small>words and drawings were cleared</small>
            </header>
            <ol>
              {view.history.map((entry) => (
                <DoodleHistoryRow
                  key={entry.round}
                  entry={entry}
                  selfId={selfId}
                  partnerName={partnerName}
                />
              ))}
            </ol>
          </section>
          <div className="doodle-recap-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                if (onInvite()) onClose();
              }}
            >
              <RotateCcw size={15} aria-hidden /> Play again
            </button>
            <button type="button" className="btn btn-ghost" onClick={onClose}>
              Back to chat
            </button>
          </div>
          {error ? (
            <p className="doodle-error" role="alert">
              {error}
            </p>
          ) : null}
        </div>
      </Modal>
    );
  }

  if (game.status !== "active") {
    return (
      <Modal
        open={open}
        onClose={onClose}
        title={title}
        eyebrow="This round is closed"
        size="md"
      >
        <div className="doodle-recap">
          <div className="doodle-recap-head">
            <span className="doodle-recap-badge" aria-hidden>
              <Paintbrush size={22} />
            </span>
            <div>
              <h3>The drawing game ended.</h3>
              <p>
                {game.status === "declined"
                  ? `${partnerName} passed on this one.`
                  : game.status === "abandoned"
                    ? "Someone left before the last round."
                    : "The last round is over."}
              </p>
            </div>
          </div>
          <div className="doodle-recap-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>
              Back to chat
            </button>
          </div>
        </div>
      </Modal>
    );
  }

  const live = liveStrokes(view, chunks, strokes, selfId);
  const lastStrokeId = strokes.length
    ? strokes[strokes.length - 1].id
    : null;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      eyebrow={
        drawing
          ? artist
            ? "Your turn to draw"
            : `${partnerName} is drawing`
          : "The reveal"
      }
      size="lg"
    >
      <div className={`doodle-game is-${view.phase}`}>
        <div className="doodle-topline">
          <span className="doodle-round-pill">
            Round {Math.min(view.round, view.max_rounds)} of {view.max_rounds}
          </span>
          <DoodleProgress view={view} />
          <span className="doodle-clock">
            <Clock3 size={13} aria-hidden />
            <GameClock
              deadline={game.turn_deadline_at}
              urgentBelow={view.phase === "reveal" ? 3 : 10}
            />
          </span>
        </div>

        <div className="doodle-scoreline" aria-label="Score">
          <span className={artist ? "is-you" : ""}>
            You <strong>{mine}</strong>
          </span>
          <span className="doodle-score-dash" aria-hidden>
            —
          </span>
          <span className={artist ? "" : "is-you"}>
            {partnerName} <strong>{theirs}</strong>
          </span>
        </div>

        <div className="doodle-stage">
          <div className="doodle-paper">
            <DoodleBoard
              strokes={strokes}
              live={live}
              round={view.round}
              disabled={!artist || !drawing}
              note={
                drawing && artist
                  ? visibleWord
                    ? `Draw “${visibleWord}”`
                    : null
                  : null
              }
              ariaLabel={
                artist ? "Your shared drawing canvas" : "Shared drawing canvas"
              }
              onLive={(stroke, seq) =>
                onLive(game.game_id, view.round, stroke, seq)
              }
              onCommit={(stroke) =>
                onStroke(game.game_id, view.round, stroke)
              }
            />

            {drawing && artist ? (
              <div className="doodle-toolrow">
                <button
                  type="button"
                  className="text-button"
                  disabled={lastStrokeId === null}
                  onClick={() => onUndo(game.game_id, view.round)}
                >
                  <Undo2 size={14} aria-hidden /> Undo
                </button>
                <button
                  type="button"
                  className="text-button"
                  disabled={strokes.length === 0}
                  onClick={() => onClear(game.game_id, view.round)}
                >
                  <RotateCcw size={14} aria-hidden /> Clear
                </button>
                {visibleWord ? null : (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => onPeek(game.game_id, view.round)}
                  >
                    <Eye size={14} aria-hidden /> My word
                  </button>
                )}
                <button
                  type="button"
                  className="text-button is-warn"
                  onClick={() => onSkip(game.game_id, view.round)}
                >
                  <X size={14} aria-hidden /> Give up
                </button>
              </div>
            ) : null}
          </div>

          <aside className="doodle-side">
            <section
              className={`doodle-prompt-card${artist ? " is-artist" : ""}`}
            >
              <span className="doodle-kicker">
                {artist ? "Your secret word" : "Guess the word"}
              </span>
              {artist ? (
                <>
                  <strong className="doodle-word">
                    {visibleWord ?? "…"}
                  </strong>
                  <small>
                    {view.category ?? "anything goes"} · don't write it
                  </small>
                </>
              ) : (
                <>
                  <strong className="doodle-hint">{view.hint}</strong>
                  <small>
                    {view.category ?? "a surprise"} · {view.word_length}{" "}
                    {view.word_length === 1 ? "letter" : "letters"}
                  </small>
                </>
              )}
            </section>

            {view.phase === "reveal" ? (
              <section className="doodle-reveal">
                <span className="doodle-reveal-kicker">
                  {view.reveal_reason === "guessed" ? (
                    <>
                      <Check size={13} aria-hidden /> Got it
                    </>
                  ) : view.reveal_reason === "skipped" ? (
                    "The artist gave up"
                  ) : (
                    "Nobody got it"
                  )}
                </span>
                <strong className="doodle-reveal-word">
                  {view.word ?? "—"}
                </strong>
                <p>
                  {view.reveal_reason === "guessed" && view.guessed_by_session_id
                    ? `${
                        view.guessed_by_session_id === selfId
                          ? "You"
                          : partnerName
                      } guessed it for ${view.round_points} points.`
                    : "This one stays a beautiful mess. No points."}
                </p>
                <button
                  type="button"
                  className="btn btn-primary btn-block"
                  onClick={() => onNext(game.game_id, view.round)}
                >
                  {view.round >= view.max_rounds ? (
                    <>
                      See final scores <ArrowRight size={15} aria-hidden />
                    </>
                  ) : (
                    <>
                      Next round <ArrowRight size={15} aria-hidden />
                    </>
                  )}
                </button>
              </section>
            ) : (
              <>
                <section className="doodle-guesses">
                  <header>
                    <span className="doodle-kicker">
                      {artist ? "Guesses" : "Your guesses"}
                    </span>
                    <small>{view.guesses.length}</small>
                  </header>
                  {view.guesses.length === 0 ? (
                    <p className="doodle-empty">
                      {artist
                        ? "No guesses yet. Make it guessable."
                        : "No guesses yet. Say what you see."}
                    </p>
                  ) : (
                    <ol>
                      {view.guesses.map((entry, index) => (
                        <li
                          key={`${entry.session_id}-${index}`}
                          className={entry.correct ? "is-correct" : ""}
                        >
                          <span className="doodle-guess-author">
                            {entry.session_id === selfId ? "You" : partnerName}
                          </span>
                          <span className="doodle-guess-text">
                            {entry.text}
                          </span>
                          {entry.correct ? (
                            <Check size={13} aria-label="correct" />
                          ) : null}
                        </li>
                      ))}
                    </ol>
                  )}
                </section>

                {artist ? (
                  <p className="doodle-tip">
                    <Lightbulb size={14} aria-hidden /> Sketch the big shapes
                    first. The clock is shared; the guesser needs time too.
                  </p>
                ) : (
                  <form className="doodle-guess-form" onSubmit={commitGuess}>
                    <input
                      className="doodle-guess-input"
                      value={guess}
                      onChange={(event) =>
                        setGuess(event.target.value.slice(0, MAX_GUESS))
                      }
                      placeholder={`What is ${partnerName} drawing?`}
                      aria-label="Your guess"
                      maxLength={MAX_GUESS}
                      autoComplete="off"
                    />
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={!normalizeGuess(guess)}
                    >
                      <Send size={14} aria-hidden /> Guess
                    </button>
                  </form>
                )}
              </>
            )}

            {error ? (
              <p className="doodle-error" role="alert">
                {error}
              </p>
            ) : null}

            <div className="doodle-side-foot">
              <button
                type="button"
                className="text-button is-warn"
                onClick={() => {
                  if (onLeave(game.game_id)) onClose();
                }}
              >
                Leave game
              </button>
              <span className="doodle-score-note">
                <Palette size={13} aria-hidden /> drawn together
              </span>
            </div>
          </aside>
        </div>
      </div>
    </Modal>
  );
}
