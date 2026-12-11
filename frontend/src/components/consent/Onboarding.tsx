import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  Dice5,
  DoorOpen,
  Heart,
  Lock,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { ApiError, api, messageFor } from "../../lib/api";
import { formatDate } from "../../lib/format";
import {
  displayNameSuggestions,
  randomDisplayName,
  validateDisplayName,
} from "../../lib/chatCopy";
import type {
  LegalDocument,
  MatchPreferences,
  VibeCatalog,
} from "../../lib/types";
import { useSession } from "../../state/SessionContext";
import { useToast } from "../../state/ToastContext";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { Avatar } from "../Avatar";
import { LegalDialog } from "../LegalDocumentView";
import { DocIcon } from "../DocIcon";
import { PreferenceFields } from "./PreferenceFields";

type Step = "name" | "vibe" | "prefs" | "consent";

const DOC_ICONS: Record<string, string> = {
  terms: "shield",
  privacy: "lock",
  guidelines: "heart",
  safety: "message",
};

export function Onboarding() {
  useDocumentTitle("Before you step in — Chatter");
  const { legal, requiredDocuments, createSession, refreshLegal } = useSession();
  const { push } = useToast();

  const [step, setStep] = useState<Step>("name");
  const [name, setName] = useState(() => randomDisplayName());
  const [suggestions, setSuggestions] = useState(() => displayNameSuggestions(3));
  const [nameError, setNameError] = useState<string | null>(null);
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [policiesAccepted, setPoliciesAccepted] = useState(false);
  const [guidelinesAccepted, setGuidelinesAccepted] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [openDoc, setOpenDoc] = useState<LegalDocument | null>(null);

  const [catalog, setCatalog] = useState<VibeCatalog | null>(null);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [interests, setInterests] = useState<string[]>([]);
  const [intent, setIntent] = useState<string | null>(null);
  const [mood, setMood] = useState<string | null>(null);

  const [preferences, setPreferences] = useState<MatchPreferences>({
    gender: null,
    looking_for: [],
    open_to_fallback: true,
    safe_lane: false,
  });

  const versionMap = useMemo(
    () =>
      new Map(
        (legal?.documents ?? []).map((document) => [
          document.slug,
          document.version,
        ]),
      ),
    [legal],
  );

  const cleanName = name.trim().replace(/\s+/g, " ");
  const vibeComplete =
    interests.length >= 3 && Boolean(intent) && Boolean(mood);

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

  const goToVibe = (event: FormEvent) => {
    event.preventDefault();
    const error = validateDisplayName(cleanName);
    if (error) {
      setNameError(error);
      return;
    }
    setNameError(null);
    setFormError(null);
    setStep("vibe");
  };

  const toggleInterest = (slug: string) => {
    setInterests((current) => {
      if (current.includes(slug)) {
        return current.filter((item) => item !== slug);
      }
      if (current.length >= 5) return current;
      return [...current, slug];
    });
    setFormError(null);
  };

  const skipVibe = () => {
    setInterests([]);
    setIntent(null);
    setMood(null);
    setFormError(null);
    setStep("prefs");
  };

  const goToPrefs = (event: FormEvent) => {
    event.preventDefault();
    if (!vibeComplete) {
      setFormError(
        "Pick 3–5 interests, what you're here for, and a mood — or skip for now.",
      );
      return;
    }
    setFormError(null);
    setStep("prefs");
  };

  const skipPreferences = () => {
    setPreferences({
      gender: null,
      looking_for: [],
      open_to_fallback: true,
      safe_lane: false,
    });
    setFormError(null);
    setStep("consent");
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const error = validateDisplayName(cleanName);
    if (error) {
      setNameError(error);
      setStep("name");
      return;
    }
    if (!ageConfirmed) {
      setFormError("Please confirm that you are 18 or older.");
      return;
    }
    if (!policiesAccepted || !guidelinesAccepted) {
      setFormError(
        "Please accept the Terms, Privacy Policy and Community Guidelines to continue.",
      );
      return;
    }
    if (requiredDocuments.length === 0) {
      setFormError("Policy documents are unavailable right now. Try again.");
      return;
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const vibe =
        interests.length >= 3 && intent && mood
          ? { interests, intent, mood }
          : {};
      await createSession({
        display_name: cleanName,
        age_confirmed: true,
        guidelines_accepted: true,
        accepted: requiredDocuments.map((document) => ({
          slug: document.slug,
          version: document.version,
        })),
        ...vibe,
        ...preferences,
      });
      push(`Welcome to Chatter, ${cleanName}.`, "success");
    } catch (error) {
      if (error instanceof ApiError && error.code === "CONSENT_REQUIRED") {
        setFormError(
          "The policies changed while you were reading. The latest versions have been loaded — review them and accept again.",
        );
        await refreshLegal();
      } else {
        setFormError(messageFor(error));
      }
      setSubmitting(false);
    }
  };

  const reroll = () => {
    setName(randomDisplayName());
    setSuggestions(displayNameSuggestions(3));
    setNameError(null);
  };

  return (
    <main id="main" className="gate-page">
      <div className="container gate-layout">
        <aside className="gate-copy">
          <span className="eyebrow">
            <Sparkles size={13} aria-hidden />
            Before you step in
          </span>
          <h1>
            Come as you are.
            <br />
            Leave as a <span className="hl serif-italic">stranger</span>.
          </h1>
          <p>
            Chatter gives you a temporary name and one anonymous conversation.
            No profile, no photos, no following anyone home.
          </p>
          <ul className="gate-points">
            <li>
              <span>
                <MessageCircle size={16} aria-hidden />
              </span>
              <div>
                <strong>One stranger at a time</strong>
                <p>No browsing. The queue introduces two adults at random.</p>
              </div>
            </li>
            <li>
              <span>
                <DoorOpen size={16} aria-hidden />
              </span>
              <div>
                <strong>The exit is always yours</strong>
                <p>End the chat, report a problem, or block and move on.</p>
              </div>
            </li>
            <li>
              <span>
                <Lock size={16} aria-hidden />
              </span>
              <div>
                <strong>Only what is needed</strong>
                <p>No email or socials. Messages go 30 days after a chat ends.</p>
              </div>
            </li>
          </ul>
          <div className="gate-stickers">
            <span className="sticker">18+ only</span>
            <span className="sticker sticker-mint">
              <Heart size={12} aria-hidden /> Be a decent human
            </span>
          </div>
          <p className="gate-footnote">
            Chatter is not an emergency service. If someone is in immediate
            danger, contact your local emergency number.
          </p>
        </aside>

        <section className="gate-card" aria-labelledby="gate-title">
          <div className="gate-progress" aria-label="Onboarding progress">
            <span className={step === "name" ? "is-current" : "is-done"}>
              <i>{step === "name" ? "1" : <Check size={11} />}</i>
              Your name
            </span>
            <b aria-hidden />
            <span
              className={
                step === "vibe"
                  ? "is-current"
                  : step === "prefs" || step === "consent"
                    ? "is-done"
                    : ""
              }
            >
              <i>
                {step === "prefs" || step === "consent" ? (
                  <Check size={11} />
                ) : (
                  "2"
                )}
              </i>
              Your vibe
            </span>
            <b aria-hidden />
            <span
              className={
                step === "prefs"
                  ? "is-current"
                  : step === "consent"
                    ? "is-done"
                    : ""
              }
            >
              <i>{step === "consent" ? <Check size={11} /> : "3"}</i>
              Preferences
            </span>
            <b aria-hidden />
            <span className={step === "consent" ? "is-current" : ""}>
              <i>4</i>
              Agreements
            </span>
          </div>

          {step === "name" ? (
            <form className="gate-step" onSubmit={goToVibe} noValidate>
              <span className="eyebrow">Step one</span>
              <h2 id="gate-title">What should we call you?</h2>
              <p className="gate-lede">
                This is the only thing a stranger sees. Use anything you like —
                it disappears with the session.
              </p>

              <div className="name-preview">
                <Avatar name={cleanName || "?"} size="lg" />
                <div>
                  <span className="mono">You'll appear as</span>
                  <strong>{cleanName || "Someone"}</strong>
                </div>
              </div>

              <label className="field name-field">
                <span className="field-label">
                  Display name
                  <span className="mono">2–24 characters</span>
                </span>
                <span className="name-input-row">
                  <input
                    className="text-input"
                    value={name}
                    onChange={(event) => {
                      setName(event.target.value);
                      setNameError(null);
                    }}
                    maxLength={24}
                    autoComplete="off"
                    spellCheck={false}
                    aria-invalid={Boolean(nameError)}
                    aria-describedby={nameError ? "name-error" : "name-hint"}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost name-reroll"
                    onClick={reroll}
                    title="Suggest a random name"
                    aria-label="Suggest a random name"
                  >
                    <Dice5 size={18} aria-hidden />
                  </button>
                </span>
                <span
                  className={`field-hint${nameError ? " field-error" : ""}`}
                  id={nameError ? "name-error" : "name-hint"}
                  role={nameError ? "alert" : undefined}
                >
                  {nameError ??
                    "Letters, numbers, spaces, hyphens or underscores. Nothing personal needed."}
                </span>
              </label>

              <div className="name-suggestions">
                <span className="mono">Or borrow one</span>
                <div>
                  {suggestions.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      className={`name-chip${cleanName === suggestion ? " is-active" : ""}`}
                      onClick={() => {
                        setName(suggestion);
                        setNameError(null);
                      }}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>

              {nameError ? (
                <p className="gate-error" role="alert">
                  {nameError}
                </p>
              ) : null}

              <div className="gate-actions">
                <button type="submit" className="btn btn-primary btn-block">
                  Next: your vibe
                  <ArrowRight size={17} aria-hidden />
                </button>
              </div>
              <p className="gate-smallprint">
                <Lock size={12} aria-hidden />
                No account, password or email. Your session lives in a secure
                cookie.
              </p>
            </form>
          ) : step === "vibe" ? (
            <form className="gate-step" onSubmit={goToPrefs} noValidate>
              <span className="eyebrow">Step two · optional</span>
              <h2 id="gate-title">What's your vibe?</h2>
              <p className="gate-lede">
                Pick a few things you'd happily talk about. They appear in the
                match intro as a first line — never as a profile.
              </p>

              {catalogError ? (
                <div className="vibe-loading" role="alert">
                  <p className="gate-error">{catalogError}</p>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => void loadCatalog()}
                  >
                    Try again
                  </button>
                </div>
              ) : !catalog ? (
                <p className="vibe-loading" role="status">
                  Loading the vibe chips…
                </p>
              ) : (
                <>
                  <fieldset className="vibe-group">
                    <legend>
                      Interests
                      <span className="mono">
                        {interests.length}/5 · pick 3–5
                      </span>
                    </legend>
                    <div className="vibe-chips">
                      {catalog.interests.map((interest) => {
                        const active = interests.includes(interest.slug);
                        return (
                          <button
                            key={interest.slug}
                            type="button"
                            className={`vibe-chip${active ? " is-active" : ""}`}
                            aria-pressed={active}
                            disabled={!active && interests.length >= 5}
                            onClick={() => toggleInterest(interest.slug)}
                          >
                            {active ? <Check size={12} aria-hidden /> : null}
                            {interest.label}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>

                  <fieldset className="vibe-group">
                    <legend>Here for</legend>
                    <div className="vibe-chips">
                      {catalog.intents.map((option) => (
                        <button
                          key={option.value}
                          type="button"
                          className={`vibe-chip${
                            intent === option.value ? " is-active" : ""
                          }`}
                          aria-pressed={intent === option.value}
                          onClick={() => {
                            setIntent(option.value);
                            setFormError(null);
                          }}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  <fieldset className="vibe-group">
                    <legend>Mood</legend>
                    <div className="vibe-chips">
                      {catalog.moods.map((option) => (
                        <button
                          key={option.value}
                          type="button"
                          className={`vibe-chip${
                            mood === option.value ? " is-active" : ""
                          }`}
                          aria-pressed={mood === option.value}
                          onClick={() => {
                            setMood(option.value);
                            setFormError(null);
                          }}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  {formError ? (
                    <p className="gate-error" role="alert">
                      {formError}
                    </p>
                  ) : null}

                  <div className="gate-actions gate-actions-split">
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => setStep("name")}
                    >
                      <ArrowLeft size={16} aria-hidden />
                      Back
                    </button>
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={!vibeComplete}
                    >
                      Next: preferences
                      <ArrowRight size={17} aria-hidden />
                    </button>
                  </div>
                  <button
                    type="button"
                    className="vibe-skip"
                    onClick={skipVibe}
                  >
                    Skip for now
                  </button>
                  <p className="gate-smallprint">
                    <Sparkles size={12} aria-hidden />
                    Only curated labels, no free text. You can skip everything
                    except the age gate and the house rules.
                  </p>
                </>
              )}

              {catalogError ? (
                <div className="gate-actions gate-actions-split">
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => setStep("name")}
                  >
                    <ArrowLeft size={16} aria-hidden />
                    Back
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={skipVibe}
                  >
                    Skip for now
                  </button>
                </div>
              ) : null}
            </form>
          ) : step === "prefs" ? (
            <form
              className="gate-step"
              onSubmit={(event) => {
                event.preventDefault();
                setFormError(null);
                setStep("consent");
              }}
              noValidate
            >
              <span className="eyebrow">Step three · optional</span>
              <h2 id="gate-title">Who would you like to meet?</h2>
              <p className="gate-lede">
                Preferences are private and only decide who enters your queue.
                They never appear in a match intro.
              </p>

              {catalogError ? (
                <div className="vibe-loading" role="alert">
                  <p className="gate-error">{catalogError}</p>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => void loadCatalog()}
                  >
                    Try again
                  </button>
                </div>
              ) : !catalog ? (
                <p className="vibe-loading" role="status">
                  Loading preference options…
                </p>
              ) : (
                <PreferenceFields
                  catalog={catalog}
                  value={preferences}
                  onChange={setPreferences}
                />
              )}

              <div className="gate-actions gate-actions-split">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => setStep("vibe")}
                >
                  <ArrowLeft size={16} aria-hidden />
                  Back
                </button>
                <button type="submit" className="btn btn-primary">
                  Next: house rules
                  <ArrowRight size={17} aria-hidden />
                </button>
              </div>
              <button
                type="button"
                className="vibe-skip"
                onClick={skipPreferences}
              >
                Skip — match me with everyone
              </button>
              <p className="gate-smallprint">
                <Lock size={12} aria-hidden />
                Defaults are everyone, widening if the queue is slow, and no
                Safe Lane. Change them any time in your session panel.
              </p>
            </form>
          ) : (
            <form className="gate-step" onSubmit={submit} noValidate>
              <span className="eyebrow">Step four</span>
              <h2 id="gate-title">The short version.</h2>
              <p className="gate-lede">
                Chatter runs on three simple agreements. The full versions are
                one tap away and always available in the footer.
              </p>

              <div className="gate-docs">
                {requiredDocuments.map((document) => (
                  <div className="gate-doc" key={document.slug}>
                    <span className="gate-doc-icon" aria-hidden>
                      <DocIcon
                        name={DOC_ICONS[document.slug] ?? "shield"}
                        size={17}
                      />
                    </span>
                    <div className="gate-doc-copy">
                      <strong>{document.title}</strong>
                      <span>
                        Version {versionMap.get(document.slug) ?? document.version} ·
                        effective {formatDate(document.effective_at)}
                      </span>
                    </div>
                    <button
                      type="button"
                      className="gate-doc-read"
                      onClick={() => setOpenDoc(document)}
                    >
                      Read
                      <ChevronRight size={13} aria-hidden />
                    </button>
                  </div>
                ))}
              </div>

              <div className="gate-checks">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={ageConfirmed}
                    onChange={(event) => {
                      setAgeConfirmed(event.target.checked);
                      setFormError(null);
                    }}
                  />
                  <span className="check-text">
                    <strong>I am 18 or older.</strong>
                    <span>Chatter is only for adults. No exceptions.</span>
                  </span>
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={policiesAccepted}
                    onChange={(event) => {
                      setPoliciesAccepted(event.target.checked);
                      setFormError(null);
                    }}
                  />
                  <span className="check-text">
                    <strong>I accept the Terms of Use and Privacy Policy.</strong>
                    <span>
                      I've read the current versions of the{" "}
                      <a href="/legal/terms" target="_blank" rel="noreferrer">
                        Terms
                      </a>{" "}
                      and{" "}
                      <a href="/legal/privacy" target="_blank" rel="noreferrer">
                        Privacy Policy
                      </a>
                      .
                    </span>
                  </span>
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={guidelinesAccepted}
                    onChange={(event) => {
                      setGuidelinesAccepted(event.target.checked);
                      setFormError(null);
                    }}
                  />
                  <span className="check-text">
                    <strong>I'll follow the Community Guidelines.</strong>
                    <span>
                      Kindness, consent and respect. No hate, harassment, spam or
                      pressure. Read the{" "}
                      <a
                        href="/legal/guidelines"
                        target="_blank"
                        rel="noreferrer"
                      >
                        guidelines
                      </a>
                      .
                    </span>
                  </span>
                </label>
              </div>

              {formError ? (
                <p className="gate-error" role="alert">
                  {formError}
                </p>
              ) : null}

              <div className="gate-actions gate-actions-split">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    setStep("prefs");
                    setFormError(null);
                  }}
                  disabled={submitting}
                >
                  <ArrowLeft size={16} aria-hidden />
                  Back
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={submitting}
                >
                  {submitting ? "Opening the door…" : "I'm ready to chat"}
                  {submitting ? null : <ArrowRight size={17} aria-hidden />}
                </button>
              </div>
              <p className="gate-smallprint">
                <ShieldCheck size={12} aria-hidden />
                You can read every policy without accepting them. Accepting is
                what opens the queue.
              </p>
            </form>
          )}
        </section>
      </div>

      <div className="gate-marquee" aria-hidden>
        <span>
          <Users size={12} /> Two adults, one conversation
        </span>
        <span>
          <ShieldCheck size={12} /> Report and block are always visible
        </span>
        <span>
          <Lock size={12} /> No permanent profile
        </span>
      </div>

      <LegalDialog
        document={openDoc}
        open={openDoc !== null}
        onClose={() => setOpenDoc(null)}
      />
    </main>
  );
}
