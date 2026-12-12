import { ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { EndedPanel } from "../components/chat/EndedPanel";
import { ChatConversation } from "../components/chat/ChatConversation";
import { ChatSidebar } from "../components/chat/ChatSidebar";
import { ConfirmDialog } from "../components/chat/ConfirmDialog";
import { ConnectionBanner } from "../components/chat/ConnectionBanner";
import { ConnectionSafetyDialog } from "../components/chat/ConnectionSafetyDialog";
import { Lobby } from "../components/chat/Lobby";
import { ReportDialog } from "../components/chat/ReportDialog";
import { Searching } from "../components/chat/Searching";
import { ConsentUpdate } from "../components/consent/ConsentUpdate";
import { Onboarding } from "../components/consent/Onboarding";
import { ErrorPanel, PageLoader } from "../components/Feedback";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useChatSocket, type ChatSocket } from "../hooks/useChatSocket";
import { usePublicConfig } from "../hooks/usePublicConfig";
import { api, messageFor } from "../lib/api";
import type {
  ConnectionState,
  ReportCategory,
  SavedConnection,
  SessionMe,
  SparkNotice,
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

  useEffect(() => {
    if (
      socket.keepUi.status === "keeping" ||
      socket.keepUi.status === "connected"
    ) {
      void refreshSession();
    }
  }, [socket.keepUi.status, socket.keepUi.matchId, refreshSession]);

  useEffect(() => {
    if (socket.connectionReady) void refreshSession();
  }, [socket.connectionReady?.connection_id, refreshSession]);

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
  const { rename, updatePreferences, logout, refreshSession } = useSession();
  const { features } = usePublicConfig();
  const { push } = useToast();
  const [dialog, setDialog] = useState<Dialog>(null);
  const [railOpen, setRailOpen] = useState(false);
  const [ringingId, setRingingId] = useState<string | null>(null);
  const [removeTarget, setRemoveTarget] = useState<SavedConnection | null>(null);
  const [safetyTarget, setSafetyTarget] = useState<SavedConnection | null>(null);
  const [withdrawTarget, setWithdrawTarget] = useState<SparkNotice | null>(null);

  // Presence is best-effort and only refreshed on session reads. While the
  // lobby shows connections, poll quietly so "Ring" is not stale, and refresh
  // as soon as the tab comes back into focus.
  useEffect(() => {
    if (
      !me.connections?.length ||
      socket.match ||
      socket.queue ||
      socket.searchStartedAt ||
      socket.ended
    ) {
      return;
    }
    const refreshIfVisible = () => {
      if (document.visibilityState === "visible") void refreshSession();
    };
    const timer = window.setInterval(refreshIfVisible, 30_000);
    window.addEventListener("focus", refreshIfVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshIfVisible);
    };
  }, [
    me.connections?.length,
    socket.match,
    socket.queue,
    socket.searchStartedAt,
    socket.ended,
    refreshSession,
  ]);

  useEffect(() => {
    if (!socket.match) {
      setDialog((current) => (current === "logout" ? current : null));
    } else {
      setSafetyTarget(null);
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

  const keepSpark = async (matchId: string) => {
    const result = await socket.keepSpark(matchId);
    if (!result) {
      push("That Spark couldn't be kept. Try again in a moment.", "error");
    } else if (result.message) {
      push(result.message, "info");
    } else if (result.state === "connected") {
      push("Connection saved. Ring each other from the lobby.", "success");
    } else {
      push(
        "Kept privately. If they keep it too, it becomes a connection.",
        "info",
      );
    }
    await refreshSession();
  };

  const withdrawSpark = async () => {
    const target = withdrawTarget;
    setWithdrawTarget(null);
    if (!target?.connectionId) return;
    try {
      await api.removeConnection(target.connectionId);
      socket.resetSparkKeep(target.matchId);
      push(
        "Keep withdrawn. The Spark stays open until it fades, and they are not told.",
        "info",
      );
      await refreshSession();
    } catch (error) {
      push(messageFor(error), "error");
    }
  };

  const ringConnection = async (connectionId: string) => {
    setRingingId(connectionId);
    try {
      await api.ringConnection(connectionId);
    } catch (error) {
      push(messageFor(error), "error");
      // Ring can fail because the other person just went away. Refresh the
      // shelf instead of leaving a stale "Ring" button that keeps failing.
      await refreshSession();
    } finally {
      setRingingId(null);
    }
  };

  const removeConnection = async () => {
    const target = removeTarget;
    setRemoveTarget(null);
    if (!target) return;
    try {
      await api.removeConnection(target.id);
      push(`${target.partner_name} was removed from your connections.`, "info");
      await refreshSession();
    } catch (error) {
      push(messageFor(error), "error");
    }
  };

  const submitConnectionSafety = async (
    connection: SavedConnection,
    category: ReportCategory,
    note: string,
    block: boolean,
  ) => {
    setSafetyTarget(null);
    try {
      const result = await api.reportConnection(connection.id, {
        category,
        note: note.trim() ? note.trim() : null,
        block,
      });
      push(
        result.state === "blocked"
          ? `${connection.partner_name} was blocked and the connection was removed.`
          : `Report sent. The connection with ${connection.partner_name} is frozen.`,
        result.state === "blocked" ? "info" : "success",
      );
      await refreshSession();
    } catch (error) {
      push(messageFor(error), "error");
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
  const baseSpark =
    socket.spark ??
    (me.spark
      ? {
          matchId: me.spark.match_id,
          partnerName: me.spark.partner_name,
          expiresAt: me.spark.expires_at,
          connectionState: me.spark.connection_state ?? "open",
          connectionId: me.spark.connection_id ?? null,
        }
      : null);
  const liveKeep =
    baseSpark &&
    socket.keepUi.matchId === baseSpark.matchId &&
    socket.keepUi.status !== "idle" &&
    socket.keepUi.status !== "error"
      ? socket.keepUi.status
      : null;
  const sparkNotice = baseSpark
    ? {
        ...baseSpark,
        connectionState:
          liveKeep === "sending"
            ? "open"
            : liveKeep ?? baseSpark.connectionState,
      }
    : null;
  const connections = me.connections ?? [];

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
                  chatEnabled={features.chat}
                  initialDraft={initialPrompt}
                  onSend={socket.sendMessage}
                  onTyping={socket.notifyTyping}
                  onStopTyping={socket.stopTyping}
                  onEnd={openEnd}
                  onReport={openReport}
                  onBlock={openBlock}
                  onOpenSafety={() => setRailOpen(true)}
                  gamesEnabled={features.games}
                  selfId={socket.selfId}
                  game={socket.game}
                  gameResult={socket.gameResult}
                  gameError={socket.gameError}
                  gameNudge={socket.gameNudge}
                  doodleChunks={socket.doodleChunks}
                  doodleStrokes={socket.doodleStrokes}
                  doodleWord={socket.doodleWord}
                  onInviteGame={socket.inviteGame}
                  onAcceptGame={socket.acceptGame}
                  onDeclineGame={socket.declineGame}
                  onMoveGame={socket.moveGame}
                  onTicTacToeMove={socket.moveTicTacToe}
                  onDoodleLive={socket.sendDoodleLive}
                  onDoodleStroke={socket.sendDoodleStroke}
                  onDoodleUndo={socket.doodleUndo}
                  onDoodleClear={socket.doodleClear}
                  onDoodleGuess={socket.doodleGuess}
                  onDoodleSkip={socket.doodleSkip}
                  onDoodleNext={socket.doodleNext}
                  onDoodlePeek={socket.doodlePeek}
                  onVoteFormat={socket.voteFormat}
                  onResolveVote={socket.resolveVote}
                  onFlag={socket.submitFlag}
                  onWrite={socket.writeStatements}
                  onGuess={socket.guessStatement}
                  onNhieAnswer={socket.answerNhie}
                  onNhieNext={socket.nextNhie}
                  onDrawCard={socket.drawCard}
                  onChooseCard={socket.chooseCard}
                  onAnswer={socket.answerPrompt}
                  onPass={socket.passRound}
                  onUnoMode={socket.unoMode}
                  onUnoPlay={socket.unoPlay}
                  onUnoDraw={socket.unoDraw}
                  onUnoPass={socket.unoPass}
                  onNudgeGame={socket.nudgeGame}
                  onLeaveGame={socket.leaveGame}
                  onClearGameError={socket.clearGameError}
                />
              ) : (
                <div className="stage-scroll">
                  {socket.ended ? (
                    <EndedPanel
                      key={socket.ended.matchId ?? socket.ended.at}
                      ended={socket.ended}
                      rating={socket.rating}
                      spark={socket.spark}
                      keep={socket.keepUi}
                      onRate={socket.rateChat}
                      onKeep={() => {
                        const spark = socket.spark;
                        if (spark) void keepSpark(spark.matchId);
                      }}
                      onWithdraw={
                        socket.spark?.connectionId
                          ? () => setWithdrawTarget(socket.spark)
                          : undefined
                      }
                      onFindAgain={startMatching}
                      onBackToLobby={socket.dismissEnded}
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
                      connections={connections}
                      ringingId={ringingId}
                      keepingSpark={socket.keepUi.status === "sending"}
                      matchingEnabled={features.matching}
                      connectionsEnabled={features.connections}
                      onKeep={(matchId) => void keepSpark(matchId)}
                      onRing={(connectionId) => void ringConnection(connectionId)}
                      onRemove={setRemoveTarget}
                      onSafety={setSafetyTarget}
                      onWithdraw={
                        sparkNotice?.connectionId
                          ? () => setWithdrawTarget(sparkNotice)
                          : undefined
                      }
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
        open={Boolean(withdrawTarget)}
        eyebrow="Connections"
        title={`Withdraw your keep for ${withdrawTarget?.partnerName ?? "this Spark"}?`}
        body="The Spark stays open until it fades, but you will not become a connection unless you both keep it again. They are never told that you withdrew."
        confirmLabel="Withdraw keep"
        onConfirm={() => void withdrawSpark()}
        onClose={() => setWithdrawTarget(null)}
      />

      <ConfirmDialog
        open={Boolean(removeTarget)}
        eyebrow="Connections"
        title={`Remove ${removeTarget?.partner_name ?? "this connection"}?`}
        body="This removes the saved connection for both of you. They are not told why, and you won't be matched through it again. You can still meet someone new in the queue."
        confirmLabel="Remove connection"
        tone="danger"
        onConfirm={() => void removeConnection()}
        onClose={() => setRemoveTarget(null)}
      />

      <ConnectionSafetyDialog
        connection={safetyTarget}
        onClose={() => setSafetyTarget(null)}
        onSubmit={(connection, category, note, block) =>
          void submitConnectionSafety(connection, category, note, block)
        }
      />

      <ConfirmDialog
        open={dialog === "logout"}
        eyebrow="Your session"
        title="Sign out of Chatter?"
        body="This closes your anonymous session on this device and removes your saved connections. If you're in a chat, the stranger will see you disconnect and the conversation will close."
        confirmLabel="Sign out"
        tone="danger"
        onConfirm={() => void signOut()}
        onClose={() => setDialog(null)}
      />
    </main>
  );
}
