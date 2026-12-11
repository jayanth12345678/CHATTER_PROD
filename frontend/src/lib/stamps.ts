import type { VibeVerdict } from "./types";

/** Mirrors the server's curated taxonomy. Slugs are validated again server-side. */
export const STAMP_OPTIONS = [
  { value: "funny", label: "Funny" },
  { value: "great-listener", label: "Great listener" },
  { value: "wholesome", label: "Wholesome" },
  { value: "chaotic-good", label: "Chaotic good" },
  { value: "deep", label: "Deep" },
  { value: "calm", label: "Calm" },
  { value: "bold", label: "Bold" },
  { value: "game-master", label: "Game master" },
  { value: "kind", label: "Kind" },
  { value: "interesting", label: "Interesting" },
] as const;

export const VERDICT_OPTIONS: { value: VibeVerdict; label: string }[] = [
  { value: "would", label: "Yes, again" },
  { value: "unsure", label: "Not sure" },
  { value: "no", label: "No, thanks" },
];

const LABELS = new Map(STAMP_OPTIONS.map((option) => [option.value, option.label]));

export function stampLabel(slug: string): string {
  return LABELS.get(slug as (typeof STAMP_OPTIONS)[number]["value"]) ?? slug;
}
