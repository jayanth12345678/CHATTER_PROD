import { ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { EndedPanel } from "../components/chat/EndedPanel";
import { ChatConversation } from "../components/chat/ChatConversation";
import { ChatSidebar } from "../components/chat/ChatSidebar";
import { ConfirmDialog } from "../components/chat/ConfirmDialog";
import { ConnectionBanner } from "../components/chat/ConnectionBanner";
import { Lobby } from "../components/chat/Lobby";
import { ReportDialog } from "../components/chat/ReportDialog";
import { Searching } from "../components/chat/Searching";
import { ConsentUpdate } from "../components/consent/ConsentUpdate";
import { Onboarding } from "../components/consent/Onboarding";
import { ErrorPanel, PageLoader } from "../components/Feedback";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useChatSocket, type ChatSocket } from "../hooks/useChatSocket";
import { messageFor } from "../lib/api";
import type {
  ConnectionState,
  ReportCategory,
  SessionMe,
} from "../lib/types";
import { useSession } from "../state/SessionContext";
import { useToast } from "../state/ToastContext";

type Dialog = "end" | "block" | "report" | "logout" | null;

const CONNECTION_LABEL: Record<ConnectionState, string> = {
  idle: "Paused",
  connecting: "Connecting",
  open: "Connected",
  reconnecting: "Reconnecting",
  offline: "Offline",
  replaced: "Opened elsewhere",
  invalid: "Signed out",
  closed: "Paused",
};

export function ChatPage() {
  const {
    me,
    legal,
    loading,
    legalError,
    sessionError,
    refreshLegal,
    refreshSession,
    sessionInvalid,
  } = useSession();
  const { push } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialPrompt = (searchParams.get("prompt") ?? "").slice(0, 800);
  const autoStart = searchParams.get("start") === "1";
  const autoStarted = useRef(false);

  const handleConsentRequired = useCallback(() => {
    void refreshSession();
    push(
      "The house rules changed. Review the latest version before rejoining the queue.",
      "info",
    );
  }, [push, refreshSession]);

  const handleInvalid = useCallback(() => {
    sessionInvalid();
    push("Your session ended. Pick a name to start again.", "info");
  }, [push, sessionInvalid]);

  const socket = useChatSocket({
    enabled: Boolean(me?.session.consent_current),
    onSessionInvalid: handleInvalid,
    onConsentRequired: handleConsentRequired,
  });

  const { clearError, joinQueue } = socket;
  // Consume the quick-start flag exactly once. Removing it from the URL keeps a
  // later refresh from silently re-queuing someone who already found a match.
  useEffect(() => {
    if (!autoStart || autoStarted.current) return;
    if (loading || !legal || !me?.session.consent_current) return;
    autoStarted.current = true;
    clearError();
    joinQueue();
    const next = new URLSearchParams(searchParams);
    next.delete("start");
    setSearchParams(next, { replace: true });
  }, [
    autoStart,
    clearError,
    joinQueue,
    legal,
    loading,
    me,
    searchParams,
    setSearchParams,
  ]);

  useEffect(() => {
    if (socket.spark || socket.rating.status === "sent") {
      void refreshSession();
    }
  }, [socket.spark?.matchId, socket.rating.status, refreshSession]);

  if (loading) {
    return <PageLoader label="Opening your anonymous session" />;
  }

  if (!legal) {
    return (
      <ErrorPanel
        title="The house rules aren't loading."
        body={
          legalError ??
          "Chatter needs the latest policies before it can open a session. Check your connection and try again."
        }
        action={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void refreshLegal()}
          >
            Try again
          </button>
        }
      />
    );
  }

  if (!me) {
    if (sessionError) {
      return (
        <ErrorPanel
          title="We couldn't reach your session."
          body={sessionError}
          action={
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                void refreshSession();
                void refreshLegal();
              }}
            >
              Try again
            </button>
          }
        />
      );
    }
    return <Onboarding />;
  }

  if (!me.session.consent_current) {
    return <ConsentUpdate />;
  }

  return (
    <ChatRoom socket={socket} me={me} initialPrompt={initialPrompt} />
  );
}

function ChatRoom({
  socket,
  me,
  initialPrompt,
}: {
  socket: ChatSocket;
  me: SessionMe;
  initialPrompt: string;
}) {
  useDocumentTitle(
    socket.match
      ? `Chat with ${socket.match.partner.display_name} — Chatter`
      : "Chat — Chatter",
  );
  const navigate = useNavigate();
  const { rename, updatePreferences, logout } = useSession();
  const { push } = useToast();
  const [dialog, setDialog] = useState<Dialog>(null);
  const [railOpen, setRailOpen] = useState(false);

  useEffect(() => {
    if (!socket.match) {
      setDialog((current) => (current === "logout" ? current : null));
    }
  }, [socket.match]);

  useEffect(() => {
    if (!socket.match) setRailOpen(false);
  }, [socket.match]);

  const partnerOnline =
    socket.presence?.online ?? socket.match?.partner.online ?? false;

  const openReport = () => {
    setRailOpen(false);
    if (socket.match) setDialog("report");
  };

  const openBlock = () => {
    setRailOpen(false);
    if (socket.match) setDialog("block");
  };

  const openEnd = () => {
    setRailOpen(false);
    if (socket.match) setDialog("end");
  };

  const startMatching = () => {
    socket.clearError();
    socket.joinQueue();
  };

  const cancelSearch = () => {
    socket.leaveQueue();
    push("Search canceled. No match was made.", "info");
  };

  const endChat = () => {
    const sent = socket.endChat();
    if (sent) {
      setDialog(null);
      push("You left the chat.", "info");
    } else {
      push("Reconnect before ending the chat.", "error");
    }
  };

  const blockPartner = () => {
    const sent = socket.blockPartner();
    if (sent) {
      setDialog(null);
      push("Blocked. You won't be matched with them again.", "info");
    } else {
      push("Reconnect before blocking this person.", "error");
    }
  };

  const submitReport = (
    category: ReportCategory,
    note: string,
    block: boolean,
  ) => {
    const sent = socket.report(category, note, block);
    if (sent) {
      setDialog(null);
      push("Report sent. This chat has ended.", "success");
    } else {
      push(
        "The report couldn't be sent. Reconnect and try again.",
        "error",
      );
    }
  };

  const signOut = async () => {
    setDialog(null);
    try {
      await logout();
      push("Signed out. Your anonymous session is closed.", "info");
    } catch (error) {
      push(messageFor(error), "error");
    } finally {
      navigate("/");
    }
  };

  const renameSession = async (name: string) => {
    await rename(name);
  };

  const partnerName = socket.match?.partner.display_name ?? "";
  const sparkNotice =
    socket.spark ??
    (me.spark
      ? {
          matchId: me.spark.match_id,
          partnerName: me.spark.partner_name,
          expiresAt: me.spark.expires_at,
        }
      : null);

  return (
    <main id="main" className="chat-page">
      <div className="container chat-page-inner">
        <div className="chat-frame">
          {!socket.match ? (
            <div className="chat-topbar">
              <span
                className={`connection-pill conn-${socket.connection}`}
                aria-live="polite"
              >
                <i aria-hidden />
                {CONNECTION_LABEL[socket.connection]}
              </span>
              <div className="chat-top-actions">
                <button
                  type="button"
                  className="rail-toggle"
                  onClick={() => setRailOpen(true)}
                  aria-expanded={railOpen}
                  aria-controls="session-rail"
                >
                  <ShieldCheck size={15} aria-hidden />
                  <span>Safety</span>
                </button>
              </div>
            </div>
          ) : null}

          <ConnectionBanner
            connection={socket.connection}
            error={socket.error}
            onRetry={() => {
              socket.clearError();
              socket.reconnectNow();
            }}
            onDismissError={socket.clearError}
          />

          <div className="chat-body">
            <div className="chat-main">
              {socket.match ? (
                <ChatConversation
                  match={socket.match}
                  messages={socket.messages}
                  partnerTyping={socket.partnerTyping}
                  presence={socket.presence}
                  connected={socket.connection === "open"}
                  initialDraft={initialPrompt}
                  onSend={socket.sendMessage}
                  onTyping={socket.notifyTyping}
                  onStopTyping={socket.stopTyping}
                  onEnd={openEnd}
                  onReport={openReport}
                  onBlock={openBlock}
                  onOpenSafety={() => setRailOpen(true)}
                />
              ) : (
                <div className="stage-scroll">
                  {socket.ended ? (
                    <EndedPanel
                      key={socket.ended.matchId ?? socket.ended.at}
                      ended={socket.ended}
                      rating={socket.rating}
                      spark={socket.spark}
                      onRate={socket.rateChat}
                      onFindAgain={startMatching}
                      onHome={() => navigate("/")}
                    />
                  ) : socket.queue || socket.searchStartedAt ? (
                    <Searching
                      queue={socket.queue}
                      startedAt={socket.searchStartedAt}
                      onCancel={cancelSearch}
                    />
                  ) : (
                    <Lobby
                      displayName={me.session.display_name}
                      onStart={startMatching}
                      starting={false}
                      stamps={me.session.stamps}
                      spark={sparkNotice}
                    />
                  )}
                </div>
              )}
            </div>

            {railOpen ? (
              <button
                type="button"
                className="rail-backdrop"
                aria-label="Close session panel"
                onClick={() => setRailOpen(false)}
              />
            ) : null}

            <aside
              id="session-rail"
              className={`chat-rail${railOpen ? " is-open" : ""}`}
              aria-label="Session and safety panel"
            >
              <ChatSidebar
                me={me}
                match={socket.match}
                partnerOnline={partnerOnline}
                onRename={renameSession}
                onUpdatePreferences={async (preferences) => {
                  await updatePreferences(preferences);
                }}
                onLogout={() => setDialog("logout")}
                onReport={openReport}
                onBlock={openBlock}
                onEnd={openEnd}
                onClose={() => setRailOpen(false)}
              />
            </aside>
          </div>
        </div>
      </div>

      {socket.match ? (
        <ReportDialog
          open={dialog === "report"}
          partnerName={partnerName}
          onClose={() => setDialog(null)}
          onSubmit={submitReport}
        />
      ) : null}

      <ConfirmDialog
        open={dialog === "end" && Boolean(socket.match)}
        eyebrow="Leaving"
        title="End this chat?"
        body={`${partnerName} will see that you left. This conversation closes for both of you, and either of you can meet someone new.`}
        confirmLabel="End chat"
        cancelLabel="Stay a little longer"
        onConfirm={endChat}
        onClose={() => setDialog(null)}
      />

      <ConfirmDialog
        open={dialog === "block" && Boolean(socket.match)}
        eyebrow="Safety"
        title={`Block ${partnerName}?`}
        body={`This ends the chat immediately and prevents you from ever being matched with ${partnerName} again. They are not told that you blocked them.`}
        confirmLabel="Block & end chat"
        tone="danger"
        onConfirm={blockPartner}
        onClose={() => setDialog(null)}
      />

      <ConfirmDialog
        open={dialog === "logout"}
        eyebrow="Your session"
        title="Sign out of Chatter?"
        body="This closes your anonymous session on this device. If you're in a chat, the stranger will see you disconnect and the conversation will close."
        confirmLabel="Sign out"
        tone="danger"
        onConfirm={() => void signOut()}
        onClose={() => setDialog(null)}
      />
    </main>
  );
}
