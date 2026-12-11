import {
  ArrowRight,
  ChevronDown,
  Dice5,
  Lock,
  Sparkles,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
} from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, api, messageFor } from "../../lib/api";
import {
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
import { usePublicConfig } from "../../hooks/usePublicConfig";
import { LegalDialog } from "../LegalDocumentView";
import { PreferenceFields } from "./PreferenceFields";
import { TurnstileGate } from "./TurnstileGate";

export function Onboarding() {
  useDocumentTitle("Start a chat — Chatter");
  const { requiredDocuments, createSession, refreshLegal } = useSession();
  const { push } = useToast();
  const { config } = usePublicConfig();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [name, setName] = useState(() => randomDisplayName());
  const [nameError, setNameError] = useState<string | null>(null);
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [policiesAccepted, setPoliciesAccepted] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [openDoc, setOpenDoc] = useState<LegalDocument | null>(null);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileReset, setTurnstileReset] = useState(0);

  const turnstileRequired = Boolean(
    config?.turnstile_required && config.turnstile_site_key,
  );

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

  const cleanName = name.trim().replace(/\s+/g, " ");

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

  const toggleInterest = (slug: string) => {
    setInterests((current) => {
      if (current.includes(slug)) {
        return current.filter((item) => item !== slug);
      }
      if (current.length >= 5) return current;
      return [...current, slug];
    });
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const error = validateDisplayName(cleanName);
    if (error) {
      setNameError(error);
      return;
    }
    if (!ageConfirmed) {
      setFormError("Confirm that you are 18 or older to continue.");
      return;
    }
    if (!policiesAccepted) {
      setFormError("Accept the house rules to continue.");
      return;
    }
    if (requiredDocuments.length === 0) {
      setFormError("The house rules are unavailable right now. Try again.");
      return;
    }
    if (turnstileRequired && !turnstileToken) {
      setFormError("Complete the human check before starting.");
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
        turnstile_token: turnstileToken ?? undefined,
        ...vibe,
        ...preferences,
      });
      push(`You're in, ${cleanName}. Finding someone now.`, "success");
      // Keep the opener a visitor picked on the landing page. The quick-start
      // flag is added here so a first-time session still auto-queues.
      const next = new URLSearchParams(searchParams);
      next.set("start", "1");
      navigate(`/chat?${next.toString()}`, { replace: true });
    } catch (error) {
      if (error instanceof ApiError && error.code === "CONSENT_REQUIRED") {
        setFormError(
          "The house rules changed while you were here. The latest versions are loaded — accept them and try again.",
        );
        await refreshLegal();
      } else {
        setFormError(messageFor(error));
      }
      if (
        error instanceof ApiError &&
        (error.code === "TURNSTILE_REQUIRED" ||
          error.code === "TURNSTILE_FAILED")
      ) {
        setTurnstileToken(null);
        setTurnstileReset((current) => current + 1);
      }
      setSubmitting(false);
    }
  };

  const reroll = () => {
    setName(randomDisplayName());
    setNameError(null);
  };

  return (
    <main id="main" className="gate-page gate-page-quick">
      <div className="container gate-quick">
        <section className="gate-card gate-quick-card" aria-labelledby="gate-title">
          <header className="gate-quick-head">
            <span className="eyebrow">
              <Sparkles size={13} aria-hidden />
              18+ · anonymous · free
            </span>
            <h1 id="gate-title">Pick a name. Start talking.</h1>
            <p className="gate-lede">
              One screen into the queue. No account, no photos, no inbox to manage.
            </p>
          </header>

          <form className="gate-step gate-quick-form" onSubmit={submit} noValidate>
            <label className="field name-field">
              <span className="field-label">
                You'll appear as
                <span className="mono">2–24 characters</span>
              </span>
              <span className="name-input-row">
                <input
                  className="text-input"
                  value={name}
                  onChange={(event) => {
                    setName(event.target.value);
                    setNameError(null);
                    setFormError(null);
                  }}
                  maxLength={24}
                  autoComplete="off"
                  spellCheck={false}
                  autoFocus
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
                {nameError ?? "A stranger sees this name and nothing else."}
              </span>
            </label>

            <div className="gate-checks gate-quick-checks">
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
                  <span>Adults only. No exceptions.</span>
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
                  <strong>I accept the house rules.</strong>
                  <span>
                    {requiredDocuments.length > 0 ? (
                      requiredDocuments.map((document, index) => (
                        <span key={document.slug}>
                          <button
                            type="button"
                            className="gate-inline-doc"
                            onClick={(event) => {
                              event.preventDefault();
                              event.stopPropagation();
                              setOpenDoc(document);
                            }}
                          >
                            {document.title}
                          </button>
                          {index < requiredDocuments.length - 1 ? " · " : "."}
                        </span>
                      ))
                    ) : (
                      <span>The policies are loading.</span>
                    )}
                  </span>
                </span>
              </label>
            </div>

            {turnstileRequired && config?.turnstile_site_key ? (
              <TurnstileGate
                siteKey={config.turnstile_site_key}
                resetSignal={turnstileReset}
                onToken={(token) => {
                  setTurnstileToken(token);
                  if (token) setFormError(null);
                }}
              />
            ) : null}

            {formError ? (
              <p className="gate-error" role="alert">
                {formError}
              </p>
            ) : null}

            <button
              type="submit"
              className="btn btn-primary btn-block btn-lg gate-quick-submit"
              disabled={
                submitting ||
                requiredDocuments.length === 0 ||
                (turnstileRequired && !turnstileToken)
              }
            >
              {submitting ? "Opening the queue…" : "Start chatting"}
              {submitting ? null : <ArrowRight size={18} aria-hidden />}
            </button>
            <p className="gate-quick-note">
              <Lock size={12} aria-hidden />
              No account. No inbox. Leave whenever you like.
            </p>
          </form>

          <details className="gate-more">
            <summary>
              <span>
                <Sparkles size={13} aria-hidden />
                Optional: tune who you meet
              </span>
              <ChevronDown size={16} aria-hidden />
            </summary>
            <div className="gate-more-body">
              {catalogError ? (
                <p className="gate-more-note">
                  Extra options are unavailable right now. You can still start.
                </p>
              ) : !catalog ? (
                <p className="gate-more-note" role="status">
                  Loading extra options…
                </p>
              ) : (
                <>
                  <fieldset className="vibe-group">
                    <legend>
                      Interests
                      <span className="mono">
                        {interests.length}/5 · optional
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
                          onClick={() => setIntent(option.value)}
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
                          onClick={() => setMood(option.value)}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  <PreferenceFields
                    catalog={catalog}
                    value={preferences}
                    onChange={setPreferences}
                    compact
                  />
                  <p className="gate-more-note">
                    Pick 3 interests, an intent and a mood to save your vibe. You
                    can change all of this later in the session panel.
                  </p>
                </>
              )}
            </div>
          </details>
        </section>

        <p className="gate-footnote gate-quick-emergency">
          Chatter is not an emergency service. If someone is in immediate danger,
          contact your local emergency number.
        </p>
      </div>

      <LegalDialog
        document={openDoc}
        open={openDoc !== null}
        onClose={() => setOpenDoc(null)}
      />
    </main>
  );
}
