import { Flag, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { REPORT_CATEGORIES } from "../../lib/chatCopy";
import type { ReportCategory, SavedConnection } from "../../lib/types";
import { Modal } from "../Modal";

/**
 * Safety stays reachable after the original room is gone. A saved connection is
 * still a stranger: reporting freezes the link, and blocking severs it. Neither
 * sends a notification.
 */
export function ConnectionSafetyDialog({
  connection,
  onClose,
  onSubmit,
}: {
  connection: SavedConnection | null;
  onClose: () => void;
  onSubmit: (
    connection: SavedConnection,
    category: ReportCategory,
    note: string,
    block: boolean,
  ) => void;
}) {
  const [category, setCategory] = useState<ReportCategory | null>(null);
  const [note, setNote] = useState("");
  const [block, setBlock] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!connection) return;
    setCategory(null);
    setNote("");
    setBlock(true);
    setError(null);
  }, [connection]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!connection) return;
    if (!category) {
      setError("Choose the closest match. It helps the safety team.");
      return;
    }
    onSubmit(connection, category, note.trim(), block);
  };

  return (
    <Modal
      open={Boolean(connection)}
      onClose={onClose}
      eyebrow="Safety"
      title={`Report or block ${connection?.partner_name ?? "this connection"}`}
      footer={
        <>
          <span className="modal-foot-note">
            Reports are private. They are not told who reported them.
          </span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            form="connection-safety-form"
            className="btn btn-danger btn-sm"
          >
            <Flag size={14} aria-hidden />
            {block ? "Report & block" : "Report"}
          </button>
        </>
      }
    >
      <form
        id="connection-safety-form"
        className="report-form"
        onSubmit={submit}
      >
        <p className="report-lede">
          This saved connection is still a stranger. A report freezes the link; a
          block removes it and prevents future pairing.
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
                  name="connection-report-category"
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
        </label>

        <label className="check report-block">
          <input
            type="checkbox"
            checked={block}
            onChange={(event) => setBlock(event.target.checked)}
          />
          <span className="check-text">
            <strong>Block and remove this connection</strong>
            <span>
              You will never be paired with this person again. They are not told
              that you blocked them.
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
