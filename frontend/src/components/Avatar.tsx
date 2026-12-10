import type { CSSProperties } from "react";
import { initialOf } from "../lib/format";

type AvatarSize = "sm" | "md" | "lg" | "xl";
type AvatarStatus = "online" | "offline" | "waiting";

interface AvatarProps {
  name: string;
  size?: AvatarSize;
  status?: AvatarStatus;
  className?: string;
}

const PALETTES = [
  { bg: "#ffd84d", ink: "#17160f" },
  { bg: "#ffb59e", ink: "#17160f" },
  { bg: "#bfe5ff", ink: "#17160f" },
  { bg: "#cfc0ff", ink: "#17160f" },
  { bg: "#b9efd0", ink: "#17160f" },
  { bg: "#ffc4d6", ink: "#17160f" },
];

function paletteFor(name: string) {
  let hash = 0;
  for (let index = 0; index < name.length; index += 1) {
    hash = (hash * 31 + name.charCodeAt(index)) % 9973;
  }
  return PALETTES[hash % PALETTES.length];
}

export function Avatar({
  name,
  size = "md",
  status,
  className = "",
}: AvatarProps) {
  const palette = paletteFor(name);
  const style = {
    "--avatar-bg": palette.bg,
    "--avatar-ink": palette.ink,
  } as CSSProperties;

  return (
    <span
      className={`avatar avatar-${size} ${className}`.trim()}
      style={style}
      aria-hidden="true"
    >
      {initialOf(name)}
      {status ? (
        <span
          className={`avatar-status${
            status === "offline"
              ? " is-offline"
              : status === "waiting"
                ? " is-waiting"
                : ""
          }`}
        />
      ) : null}
    </span>
  );
}
