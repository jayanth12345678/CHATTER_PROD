import { Check, ChevronRight, Lock, RefreshCw, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError, messageFor } from "../../lib/api";
import { formatDate } from "../../lib/format";
import type { LegalDocument } from "../../lib/types";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { useSession } from "../../state/SessionContext";
import { useToast } from "../../state/ToastContext";
import { DocIcon } from "../DocIcon";
import { LegalDialog } from "../LegalDocumentView";

export function ConsentUpdate() {
  useDocumentTitle("Updated policies — Chatter");
  const { me, legal, requiredDocuments, reaccept, refreshLegal, logout } =
    useSession();
  const { push } = useToast();
  const [agreed, setAgreed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openDoc, setOpenDoc] = useState<LegalDocument | null>(null);

  if (!me) return null;

  const missingSlugs = new Set(me.session.missing_consents);
  const changed = requiredDocuments.filter((document) =>
    missingSlugs.has(document.slug),
  );
  const documents = changed.length > 0 ? changed : requiredDocuments;
  const documentLabel =
    documents.length === 1
      ? documents[0].title
      : documents.map((document) => document.title).join(", ");

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!agreed) {
      setError("Please confirm that you have read and accept the updated policies.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await reaccept(
        requiredDocuments.map((document) => ({
          slug: document.slug,
          version: document.version,
        })),
      );
      push("Thanks. You're up to date — the queue is open.", "success");
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "CONSENT_REQUIRED") {
        await refreshLegal();
        setError(
          "The policies changed again just now. The newest versions are loaded; please review and accept once more.",
        );
      } else {
        setError(messageFor(caught));
      }
      setSubmitting(false);
    }
  };

  const signOut = async () => {
    await logout();
    push("Signed out. Your session is closed.", "info");
  };

  return (
    <main id="main" className="gate-page">
      <div className="container consent-wrap">
        <div className="consent-intro">
          <span className="eyebrow">
            <ShieldCheck size={13} aria-hidden />
            One quick thing
          </span>
          <h1>
            The house rules
            <br />
            <span className="display-accent">changed.</span>
          </h1>
          <p>
            Hi {me.session.display_name}. You accepted an earlier version of{" "}
            <strong>{documentLabel}</strong>. Before you join the queue again,
            please review the current version{documentLabel.includes(",") ? "s" : ""}{" "}
            and accept.
          </p>
          <div className="consent-note">
            <Lock size={15} aria-hidden />
            <span>
              We store the version and date of every acceptance so there is no
              ambiguity about what you agreed to.
            </span>
          </div>
        </div>

        <form className="gate-card consent-card" onSubmit={submit} noValidate>
          <div className="consent-head">
            <span className="eyebrow">Current versions</span>
            <h2>Review, then accept.</h2>
            <p>
              Your session and past chats are untouched. This only reopens the
              queue.
            </p>
          </div>

          <div className="gate-docs">
            {documents.map((document) => (
              <div className="gate-doc" key={document.slug}>
                <span className="gate-doc-icon" aria-hidden>
                  <DocIcon name={document.slug === "privacy" ? "lock" : "shield"} size={17} />
                </span>
                <div className="gate-doc-copy">
                  <strong>
                    {document.title}
                    <span className="consent-version">v{document.version}</span>
                  </strong>
                  <span>
                    Effective {formatDate(document.effective_at)} · published{" "}
                    {formatDate(document.published_at)}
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

          <p className="consent-summary">{legal?.server_time ? "The documents above are fetched live from the database." : null}</p>

          <div className="gate-checks">
            <label className="check">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(event) => {
                  setAgreed(event.target.checked);
                  setError(null);
                }}
              />
              <span className="check-text">
                <strong>
                  I have read and accept the updated{" "}
                  {documents.length === 1 ? "policy" : "policies"}.
                </strong>
                <span>
                  I understand that I need to accept the current versions before
                  starting another chat.
                </span>
              </span>
            </label>
          </div>

          {error ? (
            <p className="gate-error" role="alert">
              {error}
            </p>
          ) : null}

          <div className="gate-actions gate-actions-split">
            <button type="button" className="btn btn-ghost" onClick={signOut}>
              Sign out instead
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting}
            >
              {submitting ? "Saving…" : "Accept & keep chatting"}
              {submitting ? (
                <RefreshCw size={16} className="spin" aria-hidden />
              ) : (
                <Check size={17} aria-hidden />
              )}
            </button>
          </div>
          <p className="gate-smallprint">
            <Lock size={12} aria-hidden />
            Your acceptance is stored against this anonymous session only.
          </p>
        </form>
      </div>

      <LegalDialog
        document={openDoc}
        open={openDoc !== null}
        onClose={() => setOpenDoc(null)}
      />
    </main>
  );
}
