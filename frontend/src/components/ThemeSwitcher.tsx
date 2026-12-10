import { MoonStar, Snowflake, Sun } from "lucide-react";
import { useTheme } from "../state/ThemeContext";
import type { ThemeId } from "../lib/types";

const ICONS = {
  classic: Sun,
  christmas: Snowflake,
  midnight: MoonStar,
} as const;

export function ThemeSwitcher() {
  const { theme, setTheme, themes } = useTheme();

  return (
    <div className="theme-switcher" role="group" aria-label="Colour theme">
      {themes.map((option) => {
        const Icon = ICONS[option.id as ThemeId];
        const active = theme === option.id;
        return (
          <button
            key={option.id}
            type="button"
            className={`theme-button${active ? " is-active" : ""}`}
            onClick={() => setTheme(option.id)}
            aria-pressed={active}
            aria-label={`${option.label} theme`}
            title={`${option.label} — ${option.description}`}
          >
            <Icon size={16} aria-hidden />
            <span className="theme-button-label">{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
