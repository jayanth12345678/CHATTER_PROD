import {
  ArrowUpRight,
  Ban,
  BookOpen,
  Check,
  DoorOpen,
  Flag,
  HeartHandshake,
  Lock,
  LogOut,
  Pencil,
  ShieldCheck,
  X,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { messageFor } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { validateDisplayName } from "../../lib/chatCopy";
import type { ChatMatch, SessionMe } from "../../lib/types";
import { useToast } from "../../state/ToastContext";
import { Avatar } from "../Avatar";

export function ChatSidebar({
  me,
  match,
  partnerOnline,
  onRename,
  onLogout,
  onReport,
  onBlock,
  onEnd,
  onClose,
}: {
  me: SessionMe;
  match: ChatMatch | null;
  partnerOnline: boolean;
  onRename: (name: string) => Promise<void>;
  onLogout: () => void;
  onReport: () => void;
  onBlock: () => void;
  onEnd: () => void;
  onClose: () => void;
}) {
  const { push } = useToast();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(me.session.display_name);
  const [nameError, setNameError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setName(me.session.display_name);
  }, [me.session.display_name]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const clean = name.trim().replace(/\s+/g, " ");
    const error = validateDisplayName(clean);
    if (error) {
      setNameError(error);
      return;
    }
    if (clean === me.session.display_name) {
      setEditing(false);
      return;
    }
    setSaving(true);
    setNameError(null);
    try {
      await onRename(clean);
      setEditing(false);
      push("Name updated. It applies to your next chat.", "success");
    } catch (caught) {
      setNameError(messageFor(caught));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="rail-inner">
      <div className="rail-head">
        <span className="eyebrow">Session &amp; safety</span>
        <button
          type="button"
          className="rail-close"
          onClick={onClose}
          aria-label="Close session panel"
        >
          <X size={17} aria-hidden />
        </button>
      </div>

      {match ? (
        <section className="rail-card rail-partner" aria-label="Your stranger">
          <div className="rail-partner-head">
            <Avatar
              name={match.partner.display_name}
              size="lg"
              status={partnerOnline ? "online" : "waiting"}
            />
            <div>
              <span className="mono">Your stranger</span>
              <strong>{match.partner.display_name}</strong>
              <span className="rail-status">
                <i
                  className={`presence-dot ${
                    partnerOnline ? "is-online" : "is-waiting"
                  }`}
                  aria-hidden
                />
                {partnerOnline ? "Online now" : "Reconnecting"}
              </span>
            </div>
          </div>
          <div className="rail-action-grid">
            <button type="button" onClick={onReport}>
              <Flag size={14} aria-hidden />
              Report
            </button>
            <button type="button" onClick={onBlock}>
              <Ban size={14} aria-hidden />
              Block
            </button>
          </div>
          <button type="button" className="rail-end" onClick={onEnd}>
            <DoorOpen size={14} aria-hidden />
            End this chat
          </button>
          <p className="rail-micro">
            Report or block ends the chat immediately. Neither tells the stranger
            who reported them.
          </p>
        </section>
      ) : (
        <section className="rail-card rail-empty" aria-label="No active chat">
          <span className="rail-empty-icon" aria-hidden>
            <HeartHandshake size={20} />
          </span>
          <strong>No stranger yet</strong>
          <p>
            When you're matched, the person on the other side will appear here
            with the safety controls.
          </p>
        </section>
      )}

      <section className="rail-card rail-safety" aria-labelledby="safety-kit">
        <h2 id="safety-kit">
          <ShieldCheck size={15} aria-hidden />
          Your safety kit
        </h2>
        <ul className="rail-tips">
          <li>
            <span>01</span>
            Trust your gut. If a chat feels off, leaving is reason enough.
          </li>
          <li>
            <span>02</span>
            Keep identifying details to yourself — full name, workplace, address.
          </li>
          <li>
            <span>03</span>
            Chatter can't stop screenshots. Share only what you're comfortable
            seeing elsewhere.
          </li>
        </ul>
        <div className="rail-safety-links">
          <a href="/legal/safety" target="_blank" rel="noreferrer">
            Safety guide
            <ArrowUpRight size={12} aria-hidden />
          </a>
          <a href="/legal/guidelines" target="_blank" rel="noreferrer">
            <BookOpen size={12} aria-hidden />
            Community rules
          </a>
        </div>
      </section>

      <section className="rail-card rail-you" aria-label="Your anonymous session">
        <div className="rail-you-head">
          <Avatar name={me.session.display_name} size="sm" />
          <div>
            <span className="mono">You</span>
            <strong>{me.session.display_name}</strong>
          </div>
          {!editing ? (
            <button
              type="button"
              className="rail-edit"
              onClick={() => setEditing(true)}
              aria-label="Change display name"
            >
              <Pencil size={13} aria-hidden />
            </button>
          ) : null}
        </div>

        {editing ? (
          <form className="rail-rename" onSubmit={save}>
            <label className="field">
              <span className="field-label">
                New display name
                <span className="mono">2–24</span>
              </span>
              <input
                className="text-input"
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setNameError(null);
                }}
                maxLength={24}
                autoFocus
                aria-invalid={Boolean(nameError)}
              />
            </label>
            {nameError ? (
              <p className="rail-error" role="alert">
                {nameError}
              </p>
            ) : null}
            <p className="rail-micro">Only affects chats started from now on.</p>
            <div className="rail-rename-actions">
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={saving}
              >
                <Check size={14} aria-hidden />
                {saving ? "Saving…" : "Save"}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setEditing(false);
                  setName(me.session.display_name);
                  setNameError(null);
                }}
                disabled={saving}
              >
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <p className="rail-session-note">
            <Lock size={12} aria-hidden />
            Anonymous session. No email, no password.
          </p>
        )}

        <div className="rail-you-foot">
          <span className="mono">Expires {formatDate(me.session.expires_at)}</span>
          <button type="button" className="text-button" onClick={onLogout}>
            <LogOut size={13} aria-hidden />
            Sign out
          </button>
        </div>
      </section>

      <p className="rail-footnote">
        Chatter is not an emergency service. If someone is in immediate danger,
        contact your local emergency number.
      </p>
    </div>
  );
}
