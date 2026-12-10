import { Flag, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { REPORT_CATEGORIES } from "../../lib/chatCopy";
import type { ReportCategory } from "../../lib/types";
import { Modal } from "../Modal";

export function ReportDialog({
  open,
  partnerName,
  onClose,
  onSubmit,
}: {
  open: boolean;
  partnerName: string;
  onClose: () => void;
  onSubmit: (category: ReportCategory, note: string, block: boolean) => void;
}) {
  const [category, setCategory] = useState<ReportCategory | null>(null);
  const [note, setNote] = useState("");
  const [block, setBlock] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setCategory(null);
    setNote("");
    setBlock(true);
    setError(null);
  }, [open]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!category) {
      setError("Choose the closest match. It helps the safety team.");
      return;
    }
    setError(null);
    onSubmit(category, note.trim(), block);
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="Safety"
      title="Report this chat"
      footer={
        <>
          <span className="modal-foot-note">
            Sending a report ends this chat immediately.
          </span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            form="report-form"
            className="btn btn-danger btn-sm"
          >
            <Flag size={14} aria-hidden />
            Send report
          </button>
        </>
      }
    >
      <form id="report-form" className="report-form" onSubmit={submit}>
        <p className="report-lede">
          Reports are private. <strong>{partnerName}</strong> is not told who
          reported them. What happened?
        </p>

        <fieldset className="report-options">
          <legend className="visually-hidden">Report category</legend>
          {REPORT_CATEGORIES.map((option) => {
            const checked = category === option.value;
            return (
              <label
                className={`report-option${checked ? " is-selected" : ""}`}
                key={option.value}
              >
                <input
                  type="radio"
                  name="report-category"
                  value={option.value}
                  checked={checked}
                  onChange={() => {
                    setCategory(option.value);
                    setError(null);
                  }}
                />
                <span className="report-radio" aria-hidden />
                <span className="report-option-copy">
                  <strong>{option.label}</strong>
                  <small>{option.hint}</small>
                </span>
              </label>
            );
          })}
        </fieldset>

        <label className="field report-note">
          <span className="field-label">
            Anything else? <span className="mono">Optional · 500 max</span>
          </span>
          <textarea
            className="text-area"
            value={note}
            onChange={(event) => setNote(event.target.value)}
            maxLength={500}
            rows={3}
            placeholder="A little context can help a human reviewer."
          />
          <span className="field-hint">
            Do not include personal details you don't want stored.
          </span>
        </label>

        <label className="check report-block">
          <input
            type="checkbox"
            checked={block}
            onChange={(event) => setBlock(event.target.checked)}
          />
          <span className="check-text">
            <strong>Also block {partnerName}</strong>
            <span>
              You will never be matched with this person again. Blocking does not
              notify them.
            </span>
          </span>
        </label>

        {error ? (
          <p className="gate-error" role="alert">
            {error}
          </p>
        ) : null}

        <p className="report-privacy">
          <ShieldCheck size={13} aria-hidden />
          Reports are kept up to 180 days for safety review.
        </p>
      </form>
    </Modal>
  );
}
