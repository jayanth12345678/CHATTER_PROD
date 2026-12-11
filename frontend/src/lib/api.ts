import type {
  Acceptance,
  ConnectionKeepResult,
  IcebreakerDeck,
  IcebreakerTone,
  LegalBundle,
  LegalDocument,
  MatchPreferences,
  PublicConfig,
  PublicStats,
  SavedConnection,
  SessionCreateInput,
  SessionMe,
  VibeCatalog,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;
  readonly retryAfterMs?: number;
  readonly details?: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code: string,
    retryable = false,
    retryAfterMs?: number,
    details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryable = retryable;
    this.retryAfterMs = retryAfterMs;
    this.details = details;
  }
}

interface ErrorBody {
  error?: {
    code?: string;
    message?: string;
    retryable?: boolean;
    retry_after_ms?: number;
    details?: Record<string, unknown>;
  };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      cache: "no-store",
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      "Chatter could not be reached. Check your connection and try again.",
      0,
      "NETWORK_ERROR",
      true,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    const error = (body as ErrorBody | null)?.error;
    throw new ApiError(
      error?.message ?? "Something went wrong. Try again in a moment.",
      response.status,
      error?.code ?? "HTTP_ERROR",
      error?.retryable ?? response.status >= 500,
      error?.retry_after_ms,
      error?.details,
    );
  }

  return body as T;
}

export const api = {
  legal(): Promise<LegalBundle> {
    return request<LegalBundle>("/v1/legal");
  },

  config(): Promise<PublicConfig> {
    return request<PublicConfig>("/v1/config");
  },

  legalDocument(slug: string): Promise<LegalDocument> {
    return request<LegalDocument>(`/v1/legal/${encodeURIComponent(slug)}`);
  },

  me(): Promise<SessionMe> {
    return request<SessionMe>("/v1/sessions/me");
  },

  createSession(input: SessionCreateInput): Promise<SessionMe> {
    return request<SessionMe>("/v1/sessions", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  acceptPolicies(accepted: Acceptance[]): Promise<SessionMe> {
    return request<SessionMe>("/v1/sessions/consent", {
      method: "POST",
      body: JSON.stringify({ accepted }),
    });
  },

  rename(displayName: string): Promise<SessionMe> {
    return request<SessionMe>("/v1/sessions/me", {
      method: "PATCH",
      body: JSON.stringify({ display_name: displayName }),
    });
  },

  updatePreferences(preferences: MatchPreferences): Promise<SessionMe> {
    return request<SessionMe>("/v1/sessions/me/preferences", {
      method: "PATCH",
      body: JSON.stringify(preferences),
    });
  },

  logout(): Promise<void> {
    return request<void>("/v1/sessions/me", { method: "DELETE" });
  },

  connections(): Promise<SavedConnection[]> {
    return request<SavedConnection[]>("/v1/connections");
  },

  keepConnection(matchId: string): Promise<ConnectionKeepResult> {
    return request<ConnectionKeepResult>("/v1/connections/keep", {
      method: "POST",
      body: JSON.stringify({ match_id: matchId }),
    });
  },

  ringConnection(connectionId: string): Promise<{ match_id: string }> {
    return request<{ match_id: string }>(
      `/v1/connections/${encodeURIComponent(connectionId)}/ring`,
      { method: "POST" },
    );
  },

  removeConnection(connectionId: string): Promise<void> {
    return request<void>(
      `/v1/connections/${encodeURIComponent(connectionId)}`,
      { method: "DELETE" },
    );
  },

  reportConnection(
    connectionId: string,
    input: { category: string; note: string | null; block: boolean },
  ): Promise<{ state: "reported" | "blocked" }> {
    return request<{ state: "reported" | "blocked" }>(
      `/v1/connections/${encodeURIComponent(connectionId)}/report`,
      { method: "POST", body: JSON.stringify(input) },
    );
  },

  stats(): Promise<PublicStats> {
    return request<PublicStats>("/v1/presence/summary");
  },

  icebreakers(tone: IcebreakerTone, limit = 8): Promise<IcebreakerDeck> {
    const params = new URLSearchParams({ tone, limit: String(limit) });
    return request<IcebreakerDeck>(`/v1/icebreakers?${params.toString()}`);
  },

  vibes(): Promise<VibeCatalog> {
    return request<VibeCatalog>("/v1/vibes");
  },
};

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export function messageFor(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong. Try again.";
}
