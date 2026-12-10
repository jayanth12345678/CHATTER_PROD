import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { PublicStats } from "../lib/types";

export function useStats(enabled = true) {
  const [stats, setStats] = useState<PublicStats | null>(null);
  const [stale, setStale] = useState(false);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;

    const load = async () => {
      try {
        const next = await api.stats();
        if (!cancelled) {
          setStats(next);
          setStale(false);
        }
      } catch {
        if (!cancelled) setStale(true);
      }
    };

    void load();
    const timer = window.setInterval(load, 15_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [enabled]);

  return { stats, stale };
}
