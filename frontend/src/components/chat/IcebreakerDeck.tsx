import { ArrowUpRight, RefreshCw, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { api, messageFor } from "../../lib/api";
import type { IcebreakerPrompt, IcebreakerTone } from "../../lib/types";
import { Modal } from "../Modal";

const TONES: Array<{
  id: IcebreakerTone;
  label: string;
  hint: string;
}> = [
  {
    id: "cozy",
    label: "Cozy",
    hint: "Soft, low-stakes prompts for a quiet night.",
  },
  {
    id: "playful",
    label: "Playful",
    hint: "Silly, chaotic prompts when you want to laugh.",
  },
  {
    id: "deep",
    label: "Deep",
    hint: "A little more real. Go gently with each other.",
  },
];

type Status = "idle" | "loading" | "ready" | "error";

export function IcebreakerDeck({
  open,
  onClose,
  onPick,
}: {
  open: boolean;
  onClose: () => void;
  onPick: (prompt: string) => void;
}) {
  const [tone, setTone] = useState<IcebreakerTone>("cozy");
  const [prompts, setPrompts] = useState<IcebreakerPrompt[]>([]);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setStatus("loading");
    setError(null);

    api
      .icebreakers(tone, 8)
      .then((deck) => {
        if (cancelled) return;
        setPrompts(deck.prompts);
        setStatus("ready");
      })
      .catch((cause) => {
        if (cancelled) return;
        setError(messageFor(cause));
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [open, tone, attempt]);

  const activeTone = TONES.find((item) => item.id === tone) ?? TONES[0];

  const pick = (prompt: string) => {
    onPick(prompt);
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Break the ice"
      eyebrow="Conversation deck"
      size="lg"
      footer={
        <span className="deck-footnote">
          <Sparkles size={13} aria-hidden />
          Pick a line, make it yours, then send when you're ready.
        </span>
      }
    >
      <div className="deck-tabs" role="group" aria-label="Icebreaker tone">
        {TONES.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={tone === item.id}
            className={`deck-tab${tone === item.id ? " is-active" : ""}`}
            onClick={() => setTone(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <p className="deck-hint">{activeTone.hint}</p>

      {status === "loading" ? (
        <div className="deck-grid" aria-busy="true">
          <span className="visually-hidden">Loading prompts…</span>
          {Array.from({ length: 6 }, (_, index) => (
            <div className="deck-card is-skeleton" key={index} aria-hidden>
              <span className="deck-skeleton-line" />
              <span className="deck-skeleton-line is-short" />
            </div>
          ))}
        </div>
      ) : null}

      {status === "error" ? (
        <div className="deck-error" role="alert">
          <p>{error ?? "The deck didn't load. Try again."}</p>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => setAttempt((value) => value + 1)}
          >
            <RefreshCw size={14} aria-hidden />
            Try again
          </button>
        </div>
      ) : null}

      {status === "ready" ? (
        <div className="deck-grid">
          {prompts.map((prompt, index) => (
            <button
              type="button"
              className="deck-card"
              key={prompt.id}
              onClick={() => pick(prompt.text)}
            >
              <span className="deck-index">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="deck-text">{prompt.text}</span>
              <ArrowUpRight className="deck-arrow" size={16} aria-hidden />
            </button>
          ))}
        </div>
      ) : null}
    </Modal>
  );
}
