import {
  ArrowUp,
  Ban,
  DoorOpen,
  Flag,
  Gamepad2,
  Grid3x3,
  Heart,
  Layers2,
  Link2,
  ListChecks,
  MoreHorizontal,
  Paintbrush,
  Pencil,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { formatDuration } from "../../lib/format";
import type {
  ChatMatch,
  ChatMessage,
  DoodleLiveEvent,
  DoodleStroke,
  DoodleStrokeInput,
  DoodleWordEvent,
  GameNudge,
  GameResultPayload,
  GameType,
  GameView,
  NhieAnswer,
  RgfChoice,
  TodFormat,
  TodMode,
  TodTone,
  UnoMode,
} from "../../lib/types";
import { useElapsedSeconds } from "../../hooks/useElapsedSeconds";
import { Avatar } from "../Avatar";
import { ConnectFourDialog } from "./ConnectFour";
import { DoodleDialog } from "./Doodle";
import { GameBar } from "./GameBar";
import { IcebreakerDeck } from "./IcebreakerDeck";
import {
  NeverHaveIEverDialog,
  NhieToneDialog,
} from "./NeverHaveIEver";
import { PresenceNotice } from "./PresenceNotice";
import { RedGreenFlagDialog } from "./RedGreenFlag";
import { TicTacToeDialog } from "./TicTacToe";
import { TwoLiesDialog } from "./TwoLies";
import { UnoDialog } from "./Uno";
import {
  TruthOrDareDialog,
  TodToneDialog,
  type TodChoice,
} from "./TruthOrDare";

const MAX_MESSAGE = 800;

export function ChatConversation({
  match,
  messages,
  partnerTyping,
  presence,
  connected,
  chatEnabled = true,
  initialDraft,
  onSend,
  onTyping,
  onStopTyping,
  onEnd,
  onReport,
  onBlock,
  onOpenSafety,
  gamesEnabled,
  selfId,
  game,
  gameResult,
  gameError,
  gameNudge,
  doodleChunks,
  doodleStrokes,
  doodleWord,
  onInviteGame,
  onAcceptGame,
  onDeclineGame,
  onMoveGame,
  onTicTacToeMove,
  onDoodleLive,
  onDoodleStroke,
  onDoodleUndo,
  onDoodleClear,
  onDoodleGuess,
  onDoodleSkip,
  onDoodleNext,
  onDoodlePeek,
  onVoteFormat,
  onResolveVote,
  onFlag,
  onWrite,
  onGuess,
  onNhieAnswer,
  onNhieNext,
  onDrawCard,
  onChooseCard,
  onAnswer,
  onPass,
  onUnoMode,
  onUnoPlay,
  onUnoDraw,
  onUnoPass,
  onNudgeGame,
  onLeaveGame,
  onClearGameError,
}: {
  match: ChatMatch;
  messages: ChatMessage[];
  partnerTyping: boolean;
  presence: { online: boolean; graceSeconds?: number } | null;
  connected: boolean;
  chatEnabled?: boolean;
  initialDraft?: string;
  onSend: (body: string) => boolean;
  onTyping: () => void;
  onStopTyping: () => void;
  onEnd: () => void;
  onReport: () => void;
  onBlock: () => void;
  onOpenSafety: () => void;
  gamesEnabled: boolean;
  selfId: string | null;
  game: GameView | null;
  gameResult: GameResultPayload | null;
  gameError: string | null;
  gameNudge: GameNudge | null;
  doodleChunks: DoodleLiveEvent[];
  doodleStrokes: DoodleStroke[];
  doodleWord: DoodleWordEvent | null;
  onInviteGame: (game: GameType, tone?: TodTone) => boolean;
  onAcceptGame: (gameId: string) => boolean;
  onDeclineGame: (gameId: string) => boolean;
  onMoveGame: (gameId: string, column: number) => boolean;
  onTicTacToeMove: (gameId: string, cell: number) => boolean;
  onDoodleLive: (
    gameId: string,
    round: number,
    stroke: DoodleStrokeInput,
    seq: number,
  ) => boolean;
  onDoodleStroke: (
    gameId: string,
    round: number,
    stroke: DoodleStrokeInput,
  ) => boolean;
  onDoodleUndo: (gameId: string, round: number) => boolean;
  onDoodleClear: (gameId: string, round: number) => boolean;
  onDoodleGuess: (gameId: string, round: number, text: string) => boolean;
  onDoodleSkip: (gameId: string, round: number) => boolean;
  onDoodleNext: (gameId: string, round: number) => boolean;
  onDoodlePeek: (gameId: string, round: number) => boolean;
  onVoteFormat: (gameId: string, format: TodFormat) => boolean;
  onResolveVote: (gameId: string) => boolean;
  onFlag: (gameId: string, choice: RgfChoice) => boolean;
  onWrite: (gameId: string, statements: string[]) => boolean;
  onGuess: (gameId: string, statementId: string) => boolean;
  onNhieAnswer: (gameId: string, answer: NhieAnswer) => boolean;
  onNhieNext: (gameId: string) => boolean;
  onDrawCard: (gameId: string, mode: TodMode) => boolean;
  onChooseCard: (gameId: string, choice: TodChoice) => boolean;
  onAnswer: (gameId: string, text: string) => boolean;
  onPass: (gameId: string) => boolean;
  onUnoMode: (gameId: string, mode: UnoMode) => boolean;
  onUnoPlay: (gameId: string, cardId: string, color?: string) => boolean;
  onUnoDraw: (gameId: string) => boolean;
  onUnoPass: (gameId: string) => boolean;
  onNudgeGame: (gameId: string) => boolean;
  onLeaveGame: (gameId: string) => boolean;
  onClearGameError: () => void;
}) {
  const [draft, setDraft] = useState(initialDraft ?? "");
  const [menuOpen, setMenuOpen] = useState(false);
  const [deckOpen, setDeckOpen] = useState(false);
  const [gameOpen, setGameOpen] = useState(false);
  const [todPickerOpen, setTodPickerOpen] = useState(false);
  const [nhiePickerOpen, setNhiePickerOpen] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const elapsed = useElapsedSeconds(match.startedAt);
  const partnerOnline = presence?.online ?? match.partner.online;
  const liveGame = gamesEnabled ? game : null;
  const liveTod =
    liveGame?.game === "truth_or_dare" ? liveGame.truth_or_dare ?? null : null;
  const liveRgf =
    liveGame?.game === "red_green_flag"
      ? liveGame.red_green_flag ?? null
      : null;
  const liveTwoLies =
    liveGame?.game === "two_lies" ? liveGame.two_lies ?? null : null;
  const liveNhie =
    liveGame?.game === "never_have_i_ever"
      ? liveGame.never_have_i_ever ?? null
      : null;
  const liveDoodle =
    liveGame?.game === "guess_the_drawing"
      ? liveGame.guess_the_drawing ?? null
      : null;
  const liveUno = liveGame?.game === "uno" ? liveGame.uno ?? null : null;
  const openBoard = Boolean(liveGame && liveGame.status === "active");
  const gameOpenable = Boolean(
    liveGame && (liveGame.status === "invited" || liveGame.status === "active"),
  );
  const openGameLabel =
    liveGame?.game === "truth_or_dare"
      ? liveGame.status === "invited"
        ? "Truth or Dare invite"
        : "Open Truth or Dare"
      : liveGame?.game === "red_green_flag"
        ? liveGame.status === "invited"
          ? "Red Flag / Green Flag invite"
          : "Open Red Flag / Green Flag"
        : liveGame?.game === "two_lies"
          ? liveGame.status === "invited"
            ? "One Truth, Two Lies invite"
            : "Open One Truth, Two Lies"
          : liveGame?.game === "never_have_i_ever"
            ? liveGame.status === "invited"
              ? "Never Have I Ever invite"
              : "Open Never Have I Ever"
            : liveGame?.game === "guess_the_drawing"
              ? liveGame.status === "invited"
                ? "Guess the Drawing invite"
                : "Open Guess the Drawing"
              : liveGame?.game === "uno"
                ? liveGame.status === "invited"
                  ? "UNO invite"
                  : "Open UNO"
                : liveGame?.game === "tic_tac_toe"
                  ? liveGame.status === "invited"
                    ? "Tic Tac Toe invite"
                    : "Open Tic Tac Toe"
                  : liveGame?.status === "invited"
                    ? "Connect 4 invite"
                    : "Open Connect 4";

  useEffect(() => {
    // Accepting the invite publishes game.started for both people; opening the
    // board at that moment is the only automatic surface. A stale or finished
    // board never appears over the chat without a deliberate tap.
    if (openBoard) setGameOpen(true);
  }, [openBoard, game?.game_id]);

  useEffect(() => {
    // Only a naturally finished game opens its own recap. Leaving, declining,
    // or a timeout must close the panel, not shove it back over the chat.
    if (
      liveGame?.status === "completed" &&
      (liveTod?.phase === "complete" ||
        liveRgf?.phase === "complete" ||
        liveTwoLies?.phase === "complete" ||
        liveNhie?.phase === "complete")
    ) {
      setGameOpen(true);
    }
  }, [
    game?.game_id,
    liveGame?.status,
    liveTod?.phase,
    liveRgf?.phase,
    liveTwoLies?.phase,
    liveNhie?.phase,
  ]);

  useEffect(() => {
    // Guess the Drawing closes as won/draw rather than completed, so it opens
    // its own final-score recap when the server publishes the closing round.
    if (
      liveGame?.game === "guess_the_drawing" &&
      (liveGame.status === "won" || liveGame.status === "draw") &&
      liveDoodle?.phase === "complete"
    ) {
      setGameOpen(true);
    }
  }, [liveGame?.game, liveGame?.status, liveDoodle?.phase]);

  useEffect(() => {
    // A natural UNO win opens the recap once. A timeout-abandoned table stays
    // on the quiet strip so the panel never shoves itself over the chat.
    if (
      liveGame?.game === "uno" &&
      liveGame.status === "won" &&
      liveUno?.phase === "complete"
    ) {
      setGameOpen(true);
    }
  }, [liveGame?.game, liveGame?.status, liveUno?.phase]);

  const openCurrentGame = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(true);
  };

  const startConnectFour = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("connect4");
  };

  const startTicTacToe = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("tic_tac_toe");
  };

  const startTruthOrDare = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    setTodPickerOpen(true);
  };

  const startRedGreenFlag = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("red_green_flag");
  };

  const startTwoLies = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("two_lies");
  };

  const startNeverHaveIEver = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    setNhiePickerOpen(true);
  };

  const startUno = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("uno");
  };

  const startGuessTheDrawing = () => {
    setMenuOpen(false);
    onClearGameError();
    setGameOpen(false);
    onInviteGame("guess_the_drawing");
  };

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, partnerTyping]);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(event.target as Node)
      ) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [menuOpen]);

  const resize = () => {
    const field = textareaRef.current;
    if (!field) return;
    field.style.height = "0px";
    field.style.height = `${Math.min(field.scrollHeight, 132)}px`;
  };

  useEffect(() => {
    resize();
  }, []);

  useEffect(() => {
    // Desktop users expect the composer to be ready. On touch devices an
    // automatic focus would pop the keyboard and shift the whole layout.
    if (
      document.visibilityState === "visible" &&
      window.matchMedia("(pointer: fine)").matches
    ) {
      const field = textareaRef.current;
      if (field) {
        field.focus();
        field.setSelectionRange(field.value.length, field.value.length);
      }
    }
  }, [match.matchId]);

  const send = () => {
    const body = draft.trim();
    if (!body || !connected || !chatEnabled) return;
    const sent = onSend(body);
    if (sent) {
      setDraft("");
      onStopTyping();
      const field = textareaRef.current;
      if (field) {
        field.style.height = "0px";
        field.focus();
      }
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    send();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  };

  const usePrompt = (prompt: string) => {
    setDraft(prompt);
    window.requestAnimationFrame(() => {
      resize();
      textareaRef.current?.focus();
    });
  };

  return (
    <div className="conversation">
      <header className="convo-head">
        <div className="convo-person">
          <Avatar
            name={match.partner.display_name}
            status={partnerOnline ? "online" : "waiting"}
          />
          <div className="convo-id">
            <h2>{match.partner.display_name}</h2>
            <span className="convo-sub">
              <i
                className={`presence-dot ${
                  partnerOnline ? "is-online" : "is-waiting"
                }`}
                aria-hidden
              />
              {partnerOnline ? "Online" : "Reconnecting"}
              <b aria-hidden>·</b>
              {formatDuration(elapsed)}
              {match.connection ? (
                <>
                  <b aria-hidden>·</b>
                  <span className="convo-kept">
                    <Link2 size={11} aria-hidden /> Kept
                  </span>
                </>
              ) : null}
            </span>
          </div>
        </div>

        <div className="convo-actions">
          <button
            type="button"
            className="btn btn-ghost btn-icon btn-sm"
            aria-label="Open safety panel"
            onClick={onOpenSafety}
          >
            <ShieldCheck size={17} aria-hidden />
          </button>
          <div className="chat-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className="btn btn-ghost btn-icon btn-sm"
              aria-label="Chat options"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((current) => !current)}
            >
              <MoreHorizontal size={18} aria-hidden />
            </button>
            {menuOpen ? (
              <div className="chat-menu" role="menu">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onReport();
                  }}
                >
                  <Flag size={15} aria-hidden />
                  Report a problem
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onBlock();
                  }}
                >
                  <Ban size={15} aria-hidden />
                  Block {match.partner.display_name}
                </button>
                {gamesEnabled ? (
                  gameOpenable ? (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={openCurrentGame}
                    >
                      {liveGame?.game === "truth_or_dare" ? (
                        <Sparkles size={15} aria-hidden />
                      ) : liveGame?.game === "red_green_flag" ? (
                        <Flag size={15} aria-hidden />
                      ) : liveGame?.game === "two_lies" ? (
                        <ListChecks size={15} aria-hidden />
                      ) : liveGame?.game === "never_have_i_ever" ? (
                        <Heart size={15} aria-hidden />
                      ) : liveGame?.game === "guess_the_drawing" ? (
                        <Paintbrush size={15} aria-hidden />
                      ) : liveGame?.game === "uno" ? (
                        <Layers2 size={15} aria-hidden />
                      ) : liveGame?.game === "tic_tac_toe" ? (
                        <Pencil size={15} aria-hidden />
                      ) : (
                        <Gamepad2 size={15} aria-hidden />
                      )}
                      {openGameLabel}
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startConnectFour}
                      >
                        <Grid3x3 size={15} aria-hidden />
                        Play Connect 4
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startTicTacToe}
                      >
                        <Pencil size={15} aria-hidden />
                        Play Tic Tac Toe
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startGuessTheDrawing}
                      >
                        <Paintbrush size={15} aria-hidden />
                        Play Guess the Drawing
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startTruthOrDare}
                      >
                        <Sparkles size={15} aria-hidden />
                        Play Truth or Dare
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startRedGreenFlag}
                      >
                        <Flag size={15} aria-hidden />
                        Play Red Flag / Green Flag
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startTwoLies}
                      >
                        <ListChecks size={15} aria-hidden />
                        Play One Truth, Two Lies
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={startNeverHaveIEver}
                      >
                        <Heart size={15} aria-hidden />
                        Play Never Have I Ever
                      </button>
                      <button type="button" role="menuitem" onClick={startUno}>
                        <Layers2 size={15} aria-hidden />
                        Play UNO
                      </button>
                    </>
                  )
                ) : null}
                <span className="chat-menu-divider" aria-hidden />
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onEnd();
                  }}
                >
                  <DoorOpen size={15} aria-hidden />
                  End chat
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <PresenceNotice
        online={partnerOnline}
        graceSeconds={presence?.graceSeconds}
        partnerName={match.partner.display_name}
      />

      {gamesEnabled ? (
        <GameBar
          game={liveGame}
          selfId={selfId}
          partnerName={match.partner.display_name}
          nudge={gameNudge}
          error={gameError}
          onAccept={(gameId) => onAcceptGame(gameId)}
          onDecline={(gameId) => onDeclineGame(gameId)}
          onLeave={(gameId) => onLeaveGame(gameId)}
          onOpen={() => {
            onClearGameError();
            setGameOpen(true);
          }}
          onNudge={(gameId) => onNudgeGame(gameId)}
        />
      ) : null}

      <div
        className="message-scroll"
        ref={logRef}
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        aria-label={`Conversation with ${match.partner.display_name}`}
      >
        {messages.length === 0 ? (
          <div className="conversation-intro">
            <p>Say hi to {match.partner.display_name}.</p>
            {match.summary ? (
              <p className="intro-context">{match.summary}</p>
            ) : null}
          </div>
        ) : null}

        <ol className="message-list">
          {messages.map((message) => (
            <li
              className={`message-row ${
                message.sender === "you" ? "is-you" : "is-stranger"
              }`}
              key={message.key}
            >
              <div className="message-bubble-wrap">
                <div
                  className={`message-bubble${
                    message.pending ? " is-pending" : ""
                  }${message.failed ? " is-failed" : ""}`}
                >
                  <span className="visually-hidden">
                    {message.sender === "you"
                      ? "You said: "
                      : `${match.partner.display_name} said: `}
                  </span>
                  {message.body}
                </div>
                {message.failed || message.pending ? (
                  <span className="message-meta">
                    {message.failed ? "Not sent" : "Sending…"}
                  </span>
                ) : null}
              </div>
            </li>
          ))}
        </ol>

        {partnerTyping ? (
          <div className="partner-typing" aria-live="polite">
            <span className="visually-hidden">
              {match.partner.display_name} is typing
            </span>
            <i className="typing-dots" aria-hidden>
              <i />
              <i />
              <i />
            </i>
          </div>
        ) : null}
      </div>

      <form className="composer" onSubmit={submit}>
        <div className="composer-field">
          <textarea
            ref={textareaRef}
            className="composer-input"
            rows={1}
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value);
              resize();
              if (event.target.value.trim()) onTyping();
              else onStopTyping();
            }}
            onKeyDown={onKeyDown}
            onBlur={() => {
              if (!draft.trim()) onStopTyping();
            }}
            placeholder={
              !chatEnabled
                ? "New messages are paused. You can still leave or report."
                : connected
                  ? `Message ${match.partner.display_name}…`
                  : "Waiting for the line to come back…"
            }
            aria-label="Message"
            maxLength={MAX_MESSAGE}
            disabled={!chatEnabled}
          />
          {draft.length > MAX_MESSAGE - 200 ? (
            <span className="composer-count">
              {draft.length}/{MAX_MESSAGE}
            </span>
          ) : null}
        </div>
        <button
          type="button"
          className="composer-deck"
          onClick={() => setDeckOpen(true)}
          aria-label="Open conversation deck"
          title="Conversation deck"
        >
          <Sparkles size={17} aria-hidden />
        </button>
        <button
          type="submit"
          className="composer-send"
          disabled={!draft.trim() || !connected || !chatEnabled}
          aria-label="Send message"
        >
          <ArrowUp size={20} aria-hidden />
        </button>
      </form>

      <IcebreakerDeck
        open={deckOpen}
        onClose={() => setDeckOpen(false)}
        onPick={usePrompt}
      />

      {gamesEnabled ? (
        <>
          <TodToneDialog
            open={todPickerOpen}
            partnerName={match.partner.display_name}
            error={gameError}
            onClose={() => {
              setTodPickerOpen(false);
              onClearGameError();
            }}
            onInvite={(tone) => {
              const sent = onInviteGame("truth_or_dare", tone);
              if (sent) setTodPickerOpen(false);
            }}
          />

          <NhieToneDialog
            open={nhiePickerOpen}
            partnerName={match.partner.display_name}
            error={gameError}
            onClose={() => {
              setNhiePickerOpen(false);
              onClearGameError();
            }}
            onInvite={(tone) => {
              const sent = onInviteGame("never_have_i_ever", tone);
              if (sent) setNhiePickerOpen(false);
            }}
          />

          <TruthOrDareDialog
            open={gameOpen && liveGame?.game === "truth_or_dare"}
            game={liveGame?.game === "truth_or_dare" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            nudge={gameNudge}
            onVoteFormat={(gameId, format) => onVoteFormat(gameId, format)}
            onResolveVote={(gameId) => onResolveVote(gameId)}
            onDraw={(gameId, mode) => onDrawCard(gameId, mode)}
            onChoose={(gameId, choice) => onChooseCard(gameId, choice)}
            onAnswer={(gameId, text) => onAnswer(gameId, text)}
            onPass={(gameId) => onPass(gameId)}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onNudge={(gameId) => onNudgeGame(gameId)}
            onPlayAgain={(tone) => onInviteGame("truth_or_dare", tone)}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <RedGreenFlagDialog
            open={gameOpen && liveGame?.game === "red_green_flag"}
            game={liveGame?.game === "red_green_flag" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            onFlag={(gameId, choice) => onFlag(gameId, choice)}
            onResolve={(gameId) => onResolveVote(gameId)}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onPlayAgain={() => onInviteGame("red_green_flag")}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <TwoLiesDialog
            open={gameOpen && liveGame?.game === "two_lies"}
            game={liveGame?.game === "two_lies" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            onWrite={(gameId, statements) => onWrite(gameId, statements)}
            onGuess={(gameId, statementId) => onGuess(gameId, statementId)}
            onResolve={(gameId) => onResolveVote(gameId)}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onPlayAgain={() => onInviteGame("two_lies")}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <NeverHaveIEverDialog
            open={gameOpen && liveGame?.game === "never_have_i_ever"}
            game={liveGame?.game === "never_have_i_ever" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            onAnswer={(gameId, answer) => onNhieAnswer(gameId, answer)}
            onNext={(gameId) => onNhieNext(gameId)}
            onResolve={(gameId) => onResolveVote(gameId)}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onPlayAgain={(tone) => onInviteGame("never_have_i_ever", tone)}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <DoodleDialog
            open={gameOpen && liveGame?.game === "guess_the_drawing"}
            game={liveGame?.game === "guess_the_drawing" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            chunks={doodleChunks}
            strokes={doodleStrokes}
            wordEvent={doodleWord}
            onLive={onDoodleLive}
            onStroke={onDoodleStroke}
            onUndo={onDoodleUndo}
            onClear={onDoodleClear}
            onGuess={onDoodleGuess}
            onSkip={onDoodleSkip}
            onNext={onDoodleNext}
            onPeek={onDoodlePeek}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onInvite={() => {
              onClearGameError();
              return onInviteGame("guess_the_drawing");
            }}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <UnoDialog
            open={gameOpen && liveGame?.game === "uno"}
            game={liveGame?.game === "uno" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            onMode={(gameId, mode) => onUnoMode(gameId, mode)}
            onPlay={(gameId, cardId, color) =>
              onUnoPlay(gameId, cardId, color)
            }
            onDraw={(gameId) => onUnoDraw(gameId)}
            onPass={(gameId) => onUnoPass(gameId)}
            onResolveVote={(gameId) => onResolveVote(gameId)}
            onAccept={(gameId) => {
              const sent = onAcceptGame(gameId);
              if (sent) setGameOpen(true);
              return sent;
            }}
            onDecline={(gameId) => {
              const sent = onDeclineGame(gameId);
              setGameOpen(false);
              return sent;
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) {
                setGameOpen(false);
                return true;
              }
              return false;
            }}
            onPlayAgain={() => onInviteGame("uno")}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          <TicTacToeDialog
            open={gameOpen && liveGame?.game === "tic_tac_toe"}
            game={liveGame?.game === "tic_tac_toe" ? liveGame : null}
            result={gameResult}
            selfId={selfId}
            partnerName={match.partner.display_name}
            error={gameError}
            onMove={(gameId, cell) => onTicTacToeMove(gameId, cell)}
            onAccept={(gameId) => {
              if (onAcceptGame(gameId)) setGameOpen(true);
            }}
            onDecline={(gameId) => {
              onDeclineGame(gameId);
              setGameOpen(false);
            }}
            onLeave={(gameId) => {
              if (onLeaveGame(gameId)) setGameOpen(false);
            }}
            onInvite={() => {
              onClearGameError();
              onInviteGame("tic_tac_toe");
            }}
            onClose={() => {
              setGameOpen(false);
              onClearGameError();
            }}
          />

          {liveGame?.game !== "truth_or_dare" &&
          liveGame?.game !== "red_green_flag" &&
          liveGame?.game !== "two_lies" &&
          liveGame?.game !== "never_have_i_ever" &&
          liveGame?.game !== "guess_the_drawing" &&
          liveGame?.game !== "uno" &&
          liveGame?.game !== "tic_tac_toe" ? (
            <ConnectFourDialog
              open={gameOpen}
              game={liveGame}
              result={gameResult}
              selfId={selfId}
              partnerName={match.partner.display_name}
              error={gameError}
              onMove={(gameId, column) => onMoveGame(gameId, column)}
              onAccept={(gameId) => {
                if (onAcceptGame(gameId)) setGameOpen(true);
              }}
              onDecline={(gameId) => {
                onDeclineGame(gameId);
                setGameOpen(false);
              }}
              onLeave={(gameId) => {
                if (onLeaveGame(gameId)) setGameOpen(false);
              }}
              onInvite={() => {
                onClearGameError();
                onInviteGame("connect4");
              }}
              onClose={() => setGameOpen(false)}
            />
          ) : null}
        </>
      ) : null}
    </div>
  );
}
