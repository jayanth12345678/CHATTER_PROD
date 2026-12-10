import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { ThemeId } from "../lib/types";

interface ThemeOption {
  id: ThemeId;
  label: string;
  description: string;
  color: string;
}

export const THEMES: ThemeOption[] = [
  {
    id: "classic",
    label: "Paper",
    description: "Warm paper, ink borders, bright stickers.",
    color: "#ffd84d",
  },
  {
    id: "christmas",
    label: "Christmas",
    description: "Pine, holly red and a little snow.",
    color: "#e63946",
  },
  {
    id: "midnight",
    label: "Midnight",
    description: "Low light, warm text, same soft landing.",
    color: "#7b9bff",
  },
];

const STORAGE_KEY = "chatter-theme";
const THEME_IDS = new Set<ThemeId>(THEMES.map((theme) => theme.id));

function isTheme(value: string | null): value is ThemeId {
  return value !== null && THEME_IDS.has(value as ThemeId);
}

export function initialTheme(): ThemeId {
  if (typeof window === "undefined") return "classic";
  const fromUrl = new URLSearchParams(window.location.search).get("theme");
  if (isTheme(fromUrl)) return fromUrl;
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (isTheme(saved)) return saved;
  } catch {
    // Storage can be unavailable in private modes; fall through to seasonal.
  }
  const month = new Date().getMonth();
  return month === 11 ? "christmas" : "classic";
}

interface ThemeContextValue {
  theme: ThemeId;
  setTheme: (theme: ThemeId) => void;
  themes: ThemeOption[];
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeId>(initialTheme);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    const color = THEMES.find((item) => item.id === theme)?.color;
    if (meta && color) meta.setAttribute("content", color);
  }, [theme]);

  const setTheme = useCallback((next: ThemeId) => {
    setThemeState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // A theme preference is not important enough to break the page.
    }
  }, []);

  const value = useMemo(
    () => ({ theme, setTheme, themes: THEMES }),
    [theme, setTheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}
