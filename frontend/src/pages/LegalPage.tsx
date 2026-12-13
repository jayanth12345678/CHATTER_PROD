import {
  ArrowLeft,
  ArrowUpRight,
  BookOpen,
  Clock3,
  Database,
  FileText,
  Heart,
  Lock,
  RefreshCw,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { DocIcon } from "../components/DocIcon";
import { ErrorPanel, PageLoader } from "../components/Feedback";
import {
  LegalHighlights,
  LegalSections,
} from "../components/LegalDocumentView";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { formatDate, slugifyHeading } from "../lib/format";
import type { LegalDocument } from "../lib/types";
import { useSession } from "../state/SessionContext";
import { NotFoundPage } from "./NotFoundPage";

const DOC_ICONS: Record<string, string> = {
  terms: "shield",
  privacy: "lock",
  guidelines: "heart",
  safety: "message",
};

const CARD_TONES = ["yellow", "mint", "lilac", "sky"] as const;

export function LegalIndexPage() {
  useDocumentTitle("Policies & safety — Chatter");
  const { legal, loading, legalError, refreshLegal } = useSession();

  if (loading && !legal) {
    return <PageLoader label="Fetching the house rules" />;
  }

  if (!legal) {
    return (
      <ErrorPanel
        title="The policies aren't loading."
        body={
          legalError ??
          "These documents live in Chatter's database and couldn't be fetched. Check your connection and try again."
        }
        action={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void refreshLegal()}
          >
            Try again
          </button>
        }
      />
    );
  }

  return (
    <main id="main" className="legal-page">
      <div className="container">
        <header className="legal-hero">
          <span className="eyebrow">
            <Scale size={13} aria-hidden />
            The fine print, in plain sight
          </span>
          <h1>
            Rules, promises
            <br />
            and <span className="hl display-accent">no surprises</span>.
          </h1>
          <p>
            Every policy below is served live from Chatter's database — not a
            forgotten page from launch day. When a document changes, its version
            changes with it and you are asked to accept the current text before
            your next chat.
          </p>
          <div className="legal-hero-chips">
            <span>
              <RefreshCw size={13} aria-hidden />
              Versioned documents
            </span>
            <span>
              <Lock size={13} aria-hidden />
              Consent recorded
            </span>
            <span>
              <Database size={13} aria-hidden />
              Live from the database
            </span>
          </div>
        </header>

        <div className="legal-index-grid">
          {legal.documents.map((document, index) => {
            const required = legal.required.includes(document.slug);
            return (
              <Link
                key={document.slug}
                to={`/legal/${document.slug}`}
                className={`legal-index-card tone-${CARD_TONES[index % CARD_TONES.length]}`}
              >
                <span className="legal-index-icon" aria-hidden>
                  <DocIcon name={DOC_ICONS[document.slug] ?? "shield"} size={23} />
                </span>
                <div className="legal-index-copy">
                  <span className="legal-index-kicker">
                    <span className={`legal-required${required ? "" : " is-optional"}`}>
                      {required ? (
                        <ShieldCheck size={11} aria-hidden />
                      ) : (
                        <BookOpen size={11} aria-hidden />
                      )}
                      {required ? "Required to chat" : "Good to know"}
                    </span>
                    <span className="mono">v{document.version}</span>
                  </span>
                  <h2>{document.title}</h2>
                  <p>{document.summary}</p>
                  <span className="legal-index-foot">
                    <span>
                      <Clock3 size={11} aria-hidden />
                      Effective {formatDate(document.effective_at)}
                    </span>
                    <span className="legal-index-open">
                      Read
                      <ArrowUpRight size={13} aria-hidden />
                    </span>
                  </span>
                </div>
              </Link>
            );
          })}
        </div>

        <div className="legal-index-note">
          <FileText size={16} aria-hidden />
          <p>
            <strong>Why versions matter.</strong> Chatter stores the document
            slug, version and acceptance time for each anonymous session. If the
            text changes, the queue closes until you have read and accepted the
            new version. Reading is always free; accepting is what opens the
            queue.
          </p>
        </div>
      </div>
    </main>
  );
}

export function LegalPage() {
  const { slug = "" } = useParams();
  const { legal, loading, legalError, refreshLegal } = useSession();
  const document = legal?.documents.find((item) => item.slug === slug) ?? null;

  useDocumentTitle(
    document ? `${document.title} — Chatter` : "Policy not found — Chatter",
  );

  if (loading && !legal) {
    return <PageLoader label="Opening the document" />;
  }

  if (!legal) {
    return (
      <ErrorPanel
        title="This document isn't loading."
        body={
          legalError ??
          "Policies are fetched live from the database. Check your connection and try again."
        }
        action={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void refreshLegal()}
          >
            Try again
          </button>
        }
      />
    );
  }

  if (!document) {
    return <NotFoundPage />;
  }

  return <LegalDocumentPage document={document} />;
}

function LegalDocumentPage({ document }: { document: LegalDocument }) {
  const { legal } = useSession();
  if (!legal) return null;

  const required = legal.required.includes(document.slug);
  const sections = document.sections.map((section) => ({
    heading: section.heading,
    id: slugifyHeading(section.heading),
  }));

  return (
    <main id="main" className="legal-page">
      <div className="container legal-doc-shell">
        <aside className="legal-side">
          <Link to="/legal" className="legal-back">
            <ArrowLeft size={14} aria-hidden />
            All policies
          </Link>

          <nav className="legal-nav" aria-label="Policy documents">
            <span className="legal-nav-title">Documents</span>
            {legal.documents.map((item) => {
              const active = item.slug === document.slug;
              return (
                <Link
                  key={item.slug}
                  to={`/legal/${item.slug}`}
                  className={active ? "is-active" : ""}
                  aria-current={active ? "page" : undefined}
                >
                  <span className="legal-nav-icon" aria-hidden>
                    <DocIcon name={DOC_ICONS[item.slug] ?? "shield"} size={15} />
                  </span>
                  <span className="legal-nav-label">{item.title}</span>
                  <span className="legal-nav-version mono">v{item.version}</span>
                </Link>
              );
            })}
          </nav>

          {sections.length > 0 ? (
            <nav className="legal-toc" aria-label="On this page">
              <span className="legal-nav-title">On this page</span>
              {sections.map((section) => (
                <a key={section.id} href={`#${section.id}`}>
                  {section.heading}
                </a>
              ))}
            </nav>
          ) : null}

          <div className="legal-side-note">
            <Database size={14} aria-hidden />
            <p>
              Served from the database at version{" "}
              <strong className="mono">{document.version}</strong>. Acceptance is
              recorded against your anonymous session only.
            </p>
          </div>
        </aside>

        <article className="legal-doc">
          <header className="legal-doc-head">
            <span className="legal-doc-glyph" aria-hidden>
              <DocIcon name={DOC_ICONS[document.slug] ?? "shield"} size={30} />
            </span>
            <div className="legal-doc-badges">
              <span className={`legal-required${required ? "" : " is-optional"}`}>
                {required ? (
                  <ShieldCheck size={12} aria-hidden />
                ) : (
                  <BookOpen size={12} aria-hidden />
                )}
                {required ? "Required before chatting" : "Informational"}
              </span>
              <span className="legal-doc-version mono">v{document.version}</span>
            </div>
            <h1>{document.title}</h1>
            <p className="legal-doc-summary">{document.summary}</p>
            <dl className="legal-facts">
              <div>
                <dt>Effective</dt>
                <dd>{formatDate(document.effective_at)}</dd>
              </div>
              <div>
                <dt>Published</dt>
                <dd>{formatDate(document.published_at)}</dd>
              </div>
              <div>
                <dt>Version</dt>
                <dd className="mono">{document.version}</dd>
              </div>
            </dl>
          </header>

          <LegalHighlights document={document} />

          <LegalSections document={document} withAnchors />

          <footer className="legal-doc-foot">
            <div className="legal-doc-foot-copy">
              <span className="eyebrow">
                <RefreshCw size={12} aria-hidden />
                Version note
              </span>
              <p>
                This page is rendered from <strong>version {document.version}</strong>{" "}
                of {document.title}. If the document changes, this page updates
                immediately and anyone who accepted an earlier version is asked
                to review the new text before joining the queue again.
              </p>
              <p className="legal-doc-foot-small">
                <Lock size={11} aria-hidden />
                Consent records store the slug, version and timestamp — never the
                content of your chats.
              </p>
            </div>
            <div className="legal-doc-foot-links">
              <span>
                <Heart size={12} aria-hidden />
                Questions before you accept?
              </span>
              <Link to="/legal/safety" className="text-button">
                Read the safety guide
                <ArrowUpRight size={12} aria-hidden />
              </Link>
              <Link to="/chat?start=1" className="btn btn-primary btn-sm">
                Start chatting
                <ArrowUpRight size={14} aria-hidden />
              </Link>
            </div>
          </footer>
        </article>
      </div>
    </main>
  );
}
