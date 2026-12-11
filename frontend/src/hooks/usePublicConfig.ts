import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { FeatureFlags, PublicConfig } from "../lib/types";

/**
 * The server is the only authority for feature flags. This hook only lets the
 * UI hide an action that the server would reject anyway; a failed fetch falls
 * back to "available" so a metrics or config hiccup never hides safety actions.
 */
const FALLBACK_FEATURES: FeatureFlags = {
  chat: true,
  matching: true,
  connections: true,
  games: true,
};

export function usePublicConfig() {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setConfig(await api.config());
    } catch {
      // Server-side enforcement still applies. Do not block onboarding on a
      // cosmetic config read; Turnstile will surface a clear error if enabled.
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return {
    config,
    features: config?.features ?? FALLBACK_FEATURES,
    loading,
    reload: load,
  };
}
