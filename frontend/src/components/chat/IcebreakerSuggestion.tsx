import { Sparkles, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import type { IcebreakerPrompt } from "../../lib/types";

/**
 * One curated prompt above the composer while the chat is still empty. It is
 * deliberately quiet: no modal, no repeated instructions, and it disappears
 * for good once a message is sent or the suggestion is dismissed. The prompt
 * comes from the same session-stable deck as the full conversation deck.
 */
export function IcebreakerSuggestion({
  active,
  matchId,
  onUse,
}: {
  active: boolean;
  matchId: string;
  onUse: (prompt: string) => void;
}) {
  const [prompt, setPrompt] = useState<IcebreakerPrompt | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [used, setUsed] = useState(false);

  useEffect(() => {
    // A new match gets one fresh suggestion. Nothing from the previous room is
    // allowed to leak into the next first impression.
    setPrompt(null);
    setDismissed(false);
    setUsed(false);
  }, [matchId]);

  useEffect(() => {
    if (!active || dismissed || used) return;
    let cancelled = false;

    api
      .icebreakers("cozy", 1)
      .then((deck) => {
        if (!cancelled) setPrompt(deck.prompts[0] ?? null);
      })
      .catch(() => {
        // A failed suggestion is not worth an error banner. The deck icon is
        // still there when someone wants the full list.
        if (!cancelled) setPrompt(null);
      });

    return () => {
      cancelled = true;
    };
  }, [active, dismissed, used, matchId]);

  if (!active || dismissed || used || !prompt) return null;

  return (
    <div
      className="composer-suggestion"
      role="group"
      aria-label="Icebreaker suggestion"
    >
      <span className="composer-suggestion-tag">
        <Sparkles size={11} aria-hidden />
        Icebreaker
      </span>
      <button
        type="button"
        className="composer-suggestion-text"
        onClick={() => {
          onUse(prompt.text);
          setUsed(true);
        }}
      >
        {prompt.text}
      </button>
      <button
        type="button"
        className="composer-suggestion-dismiss"
        aria-label="Dismiss icebreaker suggestion"
        onClick={() => setDismissed(true)}
      >
        <X size={13} aria-hidden />
      </button>
    </div>
  );
}
