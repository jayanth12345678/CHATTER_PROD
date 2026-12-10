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
import { useMemo, useState, type FormEvent } from "react";
import { ApiError, messageFor } from "../../lib/api";
import { formatDate } from "../../lib/format";
import {
  displayNameSuggestions,
  randomDisplayName,
  validateDisplayName,
} from "../../lib/chatCopy";
import type { LegalDocument } from "../../lib/types";
import { useSession } from "../../state/SessionContext";
import { useToast } from "../../state/ToastContext";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { Avatar } from "../Avatar";
import { LegalDialog } from "../LegalDocumentView";
import { DocIcon } from "../DocIcon";

type Step = "name" | "consent";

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

  const goToConsent = (event: FormEvent) => {
    event.preventDefault();
    const error = validateDisplayName(cleanName);
    if (error) {
      setNameError(error);
      return;
    }
    setNameError(null);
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
      await createSession({
        display_name: cleanName,
        age_confirmed: true,
        guidelines_accepted: true,
        accepted: requiredDocuments.map((document) => ({
          slug: document.slug,
          version: document.version,
        })),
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
              <i>{step === "consent" ? <Check size={11} /> : "1"}</i>
              Your name
            </span>
            <b aria-hidden />
            <span className={step === "consent" ? "is-current" : ""}>
              <i>2</i>
              Agreements
            </span>
          </div>

          {step === "name" ? (
            <form className="gate-step" onSubmit={goToConsent} noValidate>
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
                  Next: the house rules
                  <ArrowRight size={17} aria-hidden />
                </button>
              </div>
              <p className="gate-smallprint">
                <Lock size={12} aria-hidden />
                No account, password or email. Your session lives in a secure
                cookie.
              </p>
            </form>
          ) : (
            <form className="gate-step" onSubmit={submit} noValidate>
              <span className="eyebrow">Step two</span>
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
                    setStep("name");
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
