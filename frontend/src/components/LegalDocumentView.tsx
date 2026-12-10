import { Link } from "react-router-dom";
import type { LegalDocument } from "../lib/types";
import { formatDate, slugifyHeading } from "../lib/format";
import { DocIcon } from "./DocIcon";
import { Modal } from "./Modal";

export function LegalHighlights({
  document,
  compact = false,
}: {
  document: LegalDocument;
  compact?: boolean;
}) {
  if (document.highlights.length === 0) return null;
  return (
    <div
      className={`legal-highlights${compact ? " legal-highlights-compact" : ""}`}
    >
      {document.highlights.map((highlight) => (
        <section className="legal-highlight" key={highlight.title}>
          <span className="legal-highlight-icon" aria-hidden>
            <DocIcon name={highlight.icon} size={19} />
          </span>
          <h3>{highlight.title}</h3>
          <p>{highlight.body}</p>
        </section>
      ))}
    </div>
  );
}

export function LegalSections({
  document,
  withAnchors = false,
}: {
  document: LegalDocument;
  withAnchors?: boolean;
}) {
  return (
    <div className="legal-prose">
      {document.sections.map((section) => {
        const id = slugifyHeading(section.heading);
        return (
          <section className="legal-section" key={section.heading}>
            <h2 id={withAnchors ? id : undefined}>{section.heading}</h2>
            {section.paragraphs.map((paragraph) => (
              <p key={paragraph.slice(0, 80)}>{paragraph}</p>
            ))}
            {section.bullets.length > 0 ? (
              <ul>
                {section.bullets.map((bullet) => (
                  <li key={bullet.slice(0, 80)}>{bullet}</li>
                ))}
              </ul>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}

export function LegalDialog({
  document,
  open,
  onClose,
}: {
  document: LegalDocument | null;
  open: boolean;
  onClose: () => void;
}) {
  if (!document) return null;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={document.title}
      eyebrow={`Version ${document.version} · Effective ${formatDate(
        document.effective_at,
      )}`}
      size="lg"
      closeLabel={`Close ${document.title}`}
      footer={
        <>
          <span className="modal-foot-note">
            This document is served from the database.
          </span>
          <Link
            to={`/legal/${document.slug}`}
            className="btn btn-ghost btn-sm"
            onClick={onClose}
          >
            Open full page
          </Link>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onClose}
          >
            Done reading
          </button>
        </>
      }
    >
      <p className="legal-dialog-summary">{document.summary}</p>
      <LegalHighlights document={document} compact />
      <LegalSections document={document} />
    </Modal>
  );
}
