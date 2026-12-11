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
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, messageFor } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { validateDisplayName } from "../../lib/chatCopy";
import type {
  ChatMatch,
  MatchPreferences,
  SessionMe,
  VibeCatalog,
} from "../../lib/types";
import { useToast } from "../../state/ToastContext";
import { Avatar } from "../Avatar";
import { PreferenceFields } from "../consent/PreferenceFields";

const DEFAULT_PREFERENCES: MatchPreferences = {
  gender: null,
  looking_for: [],
  open_to_fallback: true,
  safe_lane: false,
};

function preferencesSummary(
  preferences: MatchPreferences,
  catalog: VibeCatalog | null,
): string {
  const genderLabel = preferences.gender
    ? (catalog?.genders.find((option) => option.value === preferences.gender)
        ?.label ?? "Not specified")
    : "Not specified";
  const lookingLabel =
    preferences.looking_for.length === 0
      ? "Everyone"
      : preferences.looking_for
          .map(
            (value) =>
              catalog?.looking_for.find((option) => option.value === value)
                ?.label ?? value,
          )
          .join(", ");
  const extras = [
    preferences.open_to_fallback ? "widening on" : "no widening",
    preferences.safe_lane ? "Safe Lane on" : null,
  ].filter(Boolean);
  return `${genderLabel} · ${lookingLabel} · ${extras.join(" · ")}`;
}

export function ChatSidebar({
  me,
  match,
  partnerOnline,
  onRename,
  onUpdatePreferences,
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
  onUpdatePreferences: (preferences: MatchPreferences) => Promise<void>;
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

  const savedPreferences = me.session.preferences ?? DEFAULT_PREFERENCES;
  const [catalog, setCatalog] = useState<VibeCatalog | null>(null);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [prefEditing, setPrefEditing] = useState(false);
  const [prefDraft, setPrefDraft] = useState<MatchPreferences>(savedPreferences);
  const [prefError, setPrefError] = useState<string | null>(null);
  const [prefSaving, setPrefSaving] = useState(false);

  useEffect(() => {
    setName(me.session.display_name);
  }, [me.session.display_name]);

  const loadCatalog = useCallback(async () => {
    setCatalogError(null);
    try {
      setCatalog(await api.vibes());
    } catch (error) {
      setCatalogError(messageFor(error));
    }
  }, []);

  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);

  const startPrefEdit = useCallback(() => {
    setPrefDraft(me.session.preferences ?? DEFAULT_PREFERENCES);
    setPrefError(null);
    setPrefEditing(true);
  }, [me.session.preferences]);

  const savePreferences = async () => {
    setPrefSaving(true);
    setPrefError(null);
    try {
      await onUpdatePreferences(prefDraft);
      setPrefEditing(false);
      push("Matching preferences updated. They apply to your next chat.", "success");
    } catch (error) {
      setPrefError(messageFor(error));
    } finally {
      setPrefSaving(false);
    }
  };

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

      <section className="rail-card rail-prefs" aria-labelledby="rail-prefs">
        <div className="rail-prefs-head">
          <h2 id="rail-prefs">
            <SlidersHorizontal size={15} aria-hidden />
            Matching preferences
          </h2>
          <button
            type="button"
            className="rail-edit"
            onClick={() => {
              if (prefEditing) {
                setPrefEditing(false);
                setPrefError(null);
              } else {
                startPrefEdit();
              }
            }}
            aria-label={
              prefEditing ? "Close preference editor" : "Edit matching preferences"
            }
            aria-expanded={prefEditing}
          >
            {prefEditing ? (
              <X size={13} aria-hidden />
            ) : (
              <Pencil size={13} aria-hidden />
            )}
          </button>
        </div>

        {prefEditing ? (
          catalog ? (
            <>
              <PreferenceFields
                catalog={catalog}
                value={prefDraft}
                onChange={setPrefDraft}
                compact
                idPrefix="rail"
              />
              {prefError ? (
                <p className="rail-error" role="alert">
                  {prefError}
                </p>
              ) : null}
              <div className="rail-rename-actions">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => void savePreferences()}
                  disabled={prefSaving}
                >
                  <Check size={14} aria-hidden />
                  {prefSaving ? "Saving…" : "Save"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    setPrefEditing(false);
                    setPrefError(null);
                  }}
                  disabled={prefSaving}
                >
                  Cancel
                </button>
              </div>
              <p className="rail-micro">
                Applies to your next chat. Your current stranger never sees this.
              </p>
            </>
          ) : (
            <div role={catalogError ? "alert" : "status"}>
              <p className="rail-micro">
                {catalogError ?? "Loading preference options…"}
              </p>
              {catalogError ? (
                <button
                  type="button"
                  className="text-button"
                  onClick={() => void loadCatalog()}
                >
                  Try again
                </button>
              ) : null}
            </div>
          )
        ) : (
          <>
            <p className="rail-prefs-summary">
              {preferencesSummary(savedPreferences, catalog)}
            </p>
            <p className="rail-micro">
              Private. Used only to decide who enters your queue.
            </p>
          </>
        )}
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
