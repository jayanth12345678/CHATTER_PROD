import {
  AlertTriangle,
  LoaderCircle,
  MonitorSmartphone,
  RefreshCw,
  WifiOff,
  X,
} from "lucide-react";
import type { ChatError, ConnectionState } from "../../lib/types";

const ERROR_COPY: Record<string, string> = {
  RATE_LIMITED: "You're sending messages a little too quickly.",
  SERVICE_UNAVAILABLE: "Chatter's realtime service is briefly unavailable.",
  INTERNAL: "Something went wrong on our side.",
  NO_MATCH: "That match is no longer available.",
  ALREADY_MATCHED: "You're already in a chat.",
  MATCH_ENDED: "That chat has already ended.",
};

export function ConnectionBanner({
  connection,
  error,
  onRetry,
  onDismissError,
}: {
  connection: ConnectionState;
  error: ChatError | null;
  onRetry: () => void;
  onDismissError: () => void;
}) {
  return (
    <div className="connection-stack">
      {connection === "reconnecting" ? (
        <div className="connection-banner is-warning" role="status">
          <LoaderCircle size={16} className="spin" aria-hidden />
          <span>
            <strong>Reconnecting.</strong> Your chat is being held while we find
            the line again.
          </span>
          <button type="button" className="banner-action" onClick={onRetry}>
            <RefreshCw size={13} aria-hidden />
            Retry now
          </button>
        </div>
      ) : null}

      {connection === "offline" ? (
        <div className="connection-banner is-warning" role="status">
          <WifiOff size={16} aria-hidden />
          <span>
            <strong>You're offline.</strong> Chatter will reconnect when your
            connection returns.
          </span>
          <button type="button" className="banner-action" onClick={onRetry}>
            <RefreshCw size={13} aria-hidden />
            Try again
          </button>
        </div>
      ) : null}

      {connection === "replaced" ? (
        <div className="connection-banner is-warning" role="alert">
          <MonitorSmartphone size={16} aria-hidden />
          <span>
            <strong>This session opened somewhere else.</strong> Use one window
            at a time to keep the conversation in sync.
          </span>
          <button type="button" className="banner-action" onClick={onRetry}>
            <RefreshCw size={13} aria-hidden />
            Use this tab
          </button>
        </div>
      ) : null}

      {error ? (
        <div className="connection-banner is-error" role="alert">
          <AlertTriangle size={16} aria-hidden />
          <span>
            <strong>
              {error.code === "RATE_LIMITED"
                ? "Slow down a moment."
                : "The line hiccuped."}
            </strong>{" "}
            {ERROR_COPY[error.code] ?? error.message}
            {error.retryAfterMs
              ? ` Try again in ${Math.max(
                  1,
                  Math.ceil(error.retryAfterMs / 1000),
                )}s.`
              : ""}
          </span>
          {error.retryable ? (
            <button type="button" className="banner-action" onClick={onRetry}>
              <RefreshCw size={13} aria-hidden />
              Reconnect
            </button>
          ) : null}
          <button
            type="button"
            className="banner-dismiss"
            onClick={onDismissError}
            aria-label="Dismiss error"
          >
            <X size={14} aria-hidden />
          </button>
        </div>
      ) : null}
    </div>
  );
}
