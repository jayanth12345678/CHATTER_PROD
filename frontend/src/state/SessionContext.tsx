import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError, api, messageFor } from "../lib/api";
import type {
  Acceptance,
  LegalBundle,
  LegalDocument,
  MatchPreferences,
  SessionCreateInput,
  SessionMe,
} from "../lib/types";

interface SessionContextValue {
  me: SessionMe | null;
  legal: LegalBundle | null;
  loading: boolean;
  legalError: string | null;
  sessionError: string | null;
  requiredDocuments: LegalDocument[];
  createSession: (input: SessionCreateInput) => Promise<SessionMe>;
  reaccept: (accepted: Acceptance[]) => Promise<SessionMe>;
  rename: (name: string) => Promise<SessionMe>;
  updatePreferences: (preferences: MatchPreferences) => Promise<SessionMe>;
  logout: () => Promise<void>;
  refreshLegal: () => Promise<void>;
  refreshSession: () => Promise<void>;
  sessionInvalid: () => void;
  clearSessionError: () => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<SessionMe | null>(null);
  const [legal, setLegal] = useState<LegalBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [legalError, setLegalError] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);

  const loadLegal = useCallback(async () => {
    try {
      const bundle = await api.legal();
      setLegal(bundle);
      setLegalError(null);
    } catch (error) {
      setLegalError(messageFor(error));
    }
  }, []);

  const loadMe = useCallback(async () => {
    try {
      const session = await api.me();
      setMe(session);
      setSessionError(null);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setMe(null);
        setSessionError(null);
      } else {
        setSessionError(messageFor(error));
      }
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      await Promise.all([loadLegal(), loadMe()]);
      if (!cancelled) setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [loadLegal, loadMe]);

  const createSession = useCallback(async (input: SessionCreateInput) => {
    const session = await api.createSession(input);
    setMe(session);
    setSessionError(null);
    return session;
  }, []);

  const reaccept = useCallback(async (accepted: Acceptance[]) => {
    const session = await api.acceptPolicies(accepted);
    setMe(session);
    return session;
  }, []);

  const rename = useCallback(async (name: string) => {
    const session = await api.rename(name);
    setMe(session);
    return session;
  }, []);

  const updatePreferences = useCallback(
    async (preferences: MatchPreferences) => {
      const session = await api.updatePreferences(preferences);
      setMe(session);
      return session;
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setMe(null);
    }
  }, []);

  const sessionInvalid = useCallback(() => {
    setMe(null);
  }, []);

  const refreshSession = useCallback(async () => {
    await loadMe();
  }, [loadMe]);

  const requiredDocuments = useMemo(() => {
    if (!legal) return [];
    const required = new Set(legal.required);
    return legal.documents.filter((document) => required.has(document.slug));
  }, [legal]);

  const value = useMemo(
    () => ({
      me,
      legal,
      loading,
      legalError,
      sessionError,
      requiredDocuments,
      createSession,
      reaccept,
      rename,
      updatePreferences,
      logout,
      refreshLegal: loadLegal,
      refreshSession,
      sessionInvalid,
      clearSessionError: () => setSessionError(null),
    }),
    [
      me,
      legal,
      loading,
      legalError,
      sessionError,
      requiredDocuments,
      createSession,
      reaccept,
      rename,
      updatePreferences,
      logout,
      loadLegal,
      refreshSession,
      sessionInvalid,
    ],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
