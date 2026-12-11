import {
  ArrowUp,
  Ban,
  DoorOpen,
  Flag,
  Link2,
  MoreHorizontal,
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
import type { ChatMatch, ChatMessage } from "../../lib/types";
import { useElapsedSeconds } from "../../hooks/useElapsedSeconds";
import { Avatar } from "../Avatar";
import { IcebreakerDeck } from "./IcebreakerDeck";
import { PresenceNotice } from "./PresenceNotice";

const MAX_MESSAGE = 800;

export function ChatConversation({
  match,
  messages,
  partnerTyping,
  presence,
  connected,
  initialDraft,
  onSend,
  onTyping,
  onStopTyping,
  onEnd,
  onReport,
  onBlock,
  onOpenSafety,
}: {
  match: ChatMatch;
  messages: ChatMessage[];
  partnerTyping: boolean;
  presence: { online: boolean; graceSeconds?: number } | null;
  connected: boolean;
  initialDraft?: string;
  onSend: (body: string) => boolean;
  onTyping: () => void;
  onStopTyping: () => void;
  onEnd: () => void;
  onReport: () => void;
  onBlock: () => void;
  onOpenSafety: () => void;
}) {
  const [draft, setDraft] = useState(initialDraft ?? "");
  const [menuOpen, setMenuOpen] = useState(false);
  const [deckOpen, setDeckOpen] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const elapsed = useElapsedSeconds(match.startedAt);
  const partnerOnline = presence?.online ?? match.partner.online;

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
    if (!body || !connected) return;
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
              connected
                ? `Message ${match.partner.display_name}…`
                : "Waiting for the line to come back…"
            }
            aria-label="Message"
            maxLength={MAX_MESSAGE}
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
          disabled={!draft.trim() || !connected}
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
    </div>
  );
}
