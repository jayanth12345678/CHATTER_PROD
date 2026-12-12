import { useCallback, useEffect, useRef, useState } from "react";
import type {
  ApiMessage,
  ChatError,
  ChatMatch,
  ChatMessage,
  ConnectionReadyPayload,
  ConnectionState,
  EndedPayload,
  EndedState,
  Envelope,
  ErrorPayload,
  DoodleLiveEvent,
  DoodleStroke,
  DoodleStrokeEvent,
  DoodleStrokeInput,
  DoodleUndoEvent,
  DoodleWordEvent,
  GameNudge,
  GameResultPayload,
  GameType,
  GameView,
  KeepUiState,
  MatchContext,
  MatchPayload,
  NhieAnswer,
  PartnerView,
  QueueJoinedPayload,
  QueueState,
  RatedPayload,
  RatingUiState,
  ReportCategory,
  RgfChoice,
  SparkCreatedPayload,
  SparkNotice,
  TodFormat,
  TodMode,
  TodTone,
  UnoMode,
  VibeVerdict,
} from "../lib/types";
import { api, messageFor } from "../lib/api";

const PING_INTERVAL_MS = 20_000;
const TYPING_THROTTLE_MS = 2_000;
const TYPING_STOP_MS = 2_500;
const TYPING_CLEAR_MS = 4_500;
const MAX_RECONNECT_MS = 15_000;

interface PartnerPresence {
  online: boolean;
  graceSeconds?: number;
}

interface HelloAckPayload {
  server_time: string;
  session: { display_name: string; id?: string };
  consent_current: boolean;
  active_match?: {
    match_id: string;
    started_at: string;
    partner: PartnerView;
    context?: MatchContext | null;
    game?: GameView | null;
  } | null;
}

interface UseChatSocketOptions {
  enabled: boolean;
  onSessionInvalid: () => void;
  onConsentRequired: () => void;
}

function socketUrl(): string {
  const explicit = import.meta.env.VITE_WS_URL as string | undefined;
  if (explicit) return explicit;
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws`;
}

function toChatMessage(message: ApiMessage): ChatMessage {
  return {
    key: `seq-${message.seq}`,
    clientMsgId: message.client_msg_id,
    seq: message.seq,
    sender: message.sender,
    body: message.body,
    ts: message.ts,
  };
}

function toMatch(payload: MatchPayload): ChatMatch {
  return {
    matchId: payload.match_id,
    startedAt: payload.started_at,
    partner: payload.partner,
    summary: payload.context?.summary ?? undefined,
    connection: payload.context?.connection === true,
  };
}

function newClientId(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return `local-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function useChatSocket({
  enabled,
  onSessionInvalid,
  onConsentRequired,
}: UseChatSocketOptions) {
  const [connection, setConnection] = useState<ConnectionState>("idle");
  const [queue, setQueue] = useState<QueueState | null>(null);
  const [match, setMatch] = useState<ChatMatch | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [ended, setEnded] = useState<EndedState | null>(null);
  const [rating, setRating] = useState<RatingUiState>({ status: "idle", tags: [] });
  const [spark, setSpark] = useState<SparkNotice | null>(null);
  const [keepUi, setKeepUi] = useState<KeepUiState>({ status: "idle" });
  const [connectionReady, setConnectionReady] =
    useState<ConnectionReadyPayload | null>(null);
  const [selfId, setSelfId] = useState<string | null>(null);
  const [game, setGame] = useState<GameView | null>(null);
  const [gameResult, setGameResult] = useState<GameResultPayload | null>(null);
  const [gameError, setGameError] = useState<string | null>(null);
  const [gameNudge, setGameNudge] = useState<GameNudge | null>(null);
  const [doodleChunks, setDoodleChunks] = useState<DoodleLiveEvent[]>([]);
  const [doodleStrokes, setDoodleStrokes] = useState<DoodleStroke[]>([]);
  const [doodleWord, setDoodleWord] = useState<DoodleWordEvent | null>(null);
  const [presence, setPresence] = useState<PartnerPresence | null>(null);
  const [partnerTyping, setPartnerTyping] = useState(false);
  const [error, setError] = useState<ChatError | null>(null);
  const [searchStartedAt, setSearchStartedAt] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<number | null>(null);
  const pingTimer = useRef<number | null>(null);
  const typingStopTimer = useRef<number | null>(null);
  const typingClearTimer = useRef<number | null>(null);
  const nudgeClearTimer = useRef<number | null>(null);
  const lastTypingSent = useRef(0);
  const typingActive = useRef(false);
  const attempts = useRef(0);
  const closedByUs = useRef(false);
  const enabledRef = useRef(enabled);
  const readyRef = useRef(false);
  const sequence = useRef(0);
  const pendingJoin = useRef(false);
  const matchRef = useRef<ChatMatch | null>(null);
  const doodleRoundRef = useRef<number | null>(null);
  const connectionRef = useRef<ConnectionState>("idle");
  const onSessionInvalidRef = useRef(onSessionInvalid);
  const onConsentRequiredRef = useRef(onConsentRequired);
  const connectRef = useRef<() => void>(() => {});

  useEffect(() => {
    enabledRef.current = enabled;
  }, [enabled]);

  useEffect(() => {
    onSessionInvalidRef.current = onSessionInvalid;
    onConsentRequiredRef.current = onConsentRequired;
  }, [onSessionInvalid, onConsentRequired]);

  useEffect(() => {
    matchRef.current = match;
  }, [match]);

  const updateConnection = useCallback((next: ConnectionState) => {
    connectionRef.current = next;
    setConnection(next);
  }, []);

  const stopPing = useCallback(() => {
    if (pingTimer.current !== null) {
      window.clearInterval(pingTimer.current);
      pingTimer.current = null;
    }
  }, []);

  const clearReconnect = useCallback(() => {
    if (reconnectTimer.current !== null) {
      window.clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
    }
  }, []);

  const clearTypingTimers = useCallback(() => {
    if (typingStopTimer.current !== null) {
      window.clearTimeout(typingStopTimer.current);
      typingStopTimer.current = null;
    }
    if (typingClearTimer.current !== null) {
      window.clearTimeout(typingClearTimer.current);
      typingClearTimer.current = null;
    }
    typingActive.current = false;
  }, []);

  const sendFrame = useCallback((type: string, payload: Record<string, unknown> = {}) => {
    const socket = wsRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) return false;
    sequence.current += 1;
    socket.send(JSON.stringify({ type, seq: sequence.current, payload }));
    return true;
  }, []);

  const stopTyping = useCallback(() => {
    if (!matchRef.current) {
      clearTypingTimers();
      lastTypingSent.current = 0;
      return;
    }
    clearTypingTimers();
    lastTypingSent.current = 0;
    sendFrame("chat.typing", { is_typing: false });
  }, [clearTypingTimers, sendFrame]);

  const applyDoodleView = useCallback((payload: GameView | null) => {
    // The server view is the authority for committed strokes. Transient live
    // chunks only bridge the gap between pointer moves; they never overwrite a
    // stored stroke and are dropped when the round changes.
    const view =
      payload && payload.game === "guess_the_drawing"
        ? payload.guess_the_drawing ?? null
        : null;
    if (!view) {
      doodleRoundRef.current = null;
      setDoodleStrokes([]);
      setDoodleChunks([]);
      setDoodleWord(null);
      return;
    }
    // Only a genuine round change drops the targeted word. A word frame can
    // race ahead of the shared start frame on a different Redis channel, and
    // clearing on null -> 1 would make the artist's word vanish.
    if (doodleRoundRef.current !== null && doodleRoundRef.current !== view.round) {
      setDoodleChunks([]);
      setDoodleWord(null);
    }
    doodleRoundRef.current = view.round;
    setDoodleStrokes(view.strokes);
  }, []);

  const applyMatch = useCallback((payload: MatchPayload) => {
    pendingJoin.current = false;
    const next = toMatch(payload);
    matchRef.current = next;
    setMatch(next);
    setQueue(null);
    setSearchStartedAt(null);
    setEnded(null);
    setRating({ status: "idle", tags: [] });
    setSpark(null);
    setKeepUi({ status: "idle" });
    setError(null);
    setGame(payload.game ?? null);
    applyDoodleView(payload.game ?? null);
    setGameResult(null);
    setGameError(null);
    setGameNudge(null);
    setPresence({ online: payload.partner.online });
    setPartnerTyping(false);
    setMessages((current) => {
      const history = payload.messages.map(toChatMessage);
      const serverIds = new Set(
        history
          .map((message) => message.clientMsgId)
          .filter((value): value is string => Boolean(value)),
      );
      const pending = current.filter(
        (message) =>
          message.pending &&
          message.clientMsgId !== undefined &&
          !serverIds.has(message.clientMsgId),
      );
      return [...history, ...pending];
    });
  }, [applyDoodleView]);

  const handleFrame = useCallback(
    (event: MessageEvent<string>) => {
      let frame: Envelope;
      try {
        frame = JSON.parse(event.data) as Envelope;
      } catch {
        return;
      }
      if (!frame || typeof frame.type !== "string") return;

      if (frame.type === "hello.ack") {
        const payload = frame.payload as unknown as HelloAckPayload;
        readyRef.current = true;
        updateConnection("open");
        attempts.current = 0;
        setSelfId(payload.session.id ?? null);
        if (payload.active_match) {
          pendingJoin.current = false;
          const next: ChatMatch = {
            matchId: payload.active_match.match_id,
            startedAt: payload.active_match.started_at,
            partner: payload.active_match.partner,
            summary: payload.active_match.context?.summary ?? undefined,
            connection: payload.active_match.context?.connection === true,
          };
          matchRef.current = next;
          setMatch(next);
          setGame(payload.active_match.game ?? null);
          applyDoodleView(payload.active_match.game ?? null);
          setGameResult(null);
          setGameError(null);
          setGameNudge(null);
          setPresence({ online: payload.active_match.partner.online });
        } else {
          setMatch(null);
          matchRef.current = null;
          setGame(null);
          applyDoodleView(null);
          setGameResult(null);
          setGameError(null);
          setGameNudge(null);
          if (pendingJoin.current) {
            sendFrame("queue.join");
          }
        }
        if (!payload.consent_current) {
          onConsentRequiredRef.current();
        }
        return;
      }

      if (
        frame.type === "match.resumed" ||
        frame.type === "queue.matched" ||
        frame.type === "connection.matched"
      ) {
        clearTypingTimers();
        applyMatch(frame.payload as unknown as MatchPayload);
        return;
      }

      if (frame.type === "queue.joined") {
        const payload = frame.payload as unknown as QueueJoinedPayload;
        pendingJoin.current = true;
        setQueue({
          position: payload.position ?? 0,
          queuedAt: payload.queued_at ?? new Date().toISOString(),
          onlineCount: payload.online_count ?? 0,
        });
        setSearchStartedAt((current) => current ?? payload.queued_at ?? new Date().toISOString());
        setEnded(null);
        setError(null);
        return;
      }

      if (frame.type === "queue.left") {
        pendingJoin.current = false;
        setQueue(null);
        setSearchStartedAt(null);
        return;
      }

      if (frame.type === "chat.message") {
        const payload = frame.payload as unknown as ApiMessage;
        if (!payload || typeof payload.body !== "string") return;
        setMessages((current) => {
          const incoming = toChatMessage(payload);
          if (
            incoming.seq !== undefined &&
            current.some((message) => message.seq === incoming.seq)
          ) {
            return current;
          }
          if (incoming.clientMsgId) {
            const index = current.findIndex(
              (message) =>
                message.clientMsgId === incoming.clientMsgId &&
                message.sender === incoming.sender,
            );
            if (index >= 0) {
              const next = [...current];
              next[index] = { ...incoming, key: current[index].key };
              return next;
            }
          }
          return [...current, incoming];
        });
        return;
      }

      if (frame.type === "chat.typing") {
        const payload = frame.payload as { is_typing?: boolean };
        const typing = Boolean(payload.is_typing);
        setPartnerTyping(typing);
        if (typingClearTimer.current !== null) {
          window.clearTimeout(typingClearTimer.current);
          typingClearTimer.current = null;
        }
        if (typing) {
          typingClearTimer.current = window.setTimeout(() => {
            setPartnerTyping(false);
          }, TYPING_CLEAR_MS);
        }
        return;
      }

      if (frame.type === "presence.update") {
        const payload = frame.payload as { online?: boolean; grace_seconds?: number };
        const online = Boolean(payload.online);
        setPresence({ online, graceSeconds: payload.grace_seconds });
        setMatch((current) =>
          current
            ? { ...current, partner: { ...current.partner, online } }
            : current,
        );
        return;
      }

      if (frame.type === "chat.ended") {
        const payload = frame.payload as unknown as EndedPayload;
        const partnerName = matchRef.current?.partner.display_name;
        pendingJoin.current = false;
        matchRef.current = null;
        setMatch(null);
        setQueue(null);
        setSearchStartedAt(null);
        setRating({ status: "idle", tags: [] });
        setPresence(null);
        setPartnerTyping(false);
        setGame(null);
        applyDoodleView(null);
        setGameResult(null);
        setGameError(null);
        setGameNudge(null);
        clearTypingTimers();
        setEnded({
          matchId: payload.match_id,
          reason: payload.reason ?? "left",
          by: payload.by ?? "system",
          at: payload.ended_at ?? new Date().toISOString(),
          partnerName,
          ratingEligible: payload.rating_eligible === true,
          ratingReason: payload.rating_reason,
          fromConnection: payload.from_connection === true,
        });
        return;
      }

      if (frame.type === "vibe.rated") {
        const payload = frame.payload as unknown as RatedPayload;
        setRating({
          status: "sent",
          verdict: payload.verdict,
          tags: Array.isArray(payload.tags) ? payload.tags : [],
          alreadyRated: Boolean(payload.already_rated),
        });
        if (payload.spark?.expires_at) {
          setSpark({
            matchId: payload.spark.match_id,
            partnerName: payload.spark.partner_name ?? undefined,
            expiresAt: payload.spark.expires_at,
            connectionState: "open",
          });
        }
        return;
      }

      if (frame.type === "spark.created") {
        const payload = frame.payload as unknown as SparkCreatedPayload;
        setSpark({
          matchId: payload.match_id,
          partnerName: payload.partner?.display_name,
          expiresAt: payload.expires_at,
          connectionState: "open",
        });
        return;
      }

      if (frame.type === "connection.ready") {
        const payload = frame.payload as unknown as ConnectionReadyPayload;
        // A Spark is created per match. Ignore a ready event from an older
        // match so a rapid keep -> new-chat -> keep sequence cannot relabel
        // the new Spark as connected.
        if (
          payload.match_id &&
          matchRef.current &&
          payload.match_id !== matchRef.current.matchId
        ) {
          return;
        }
        setConnectionReady(payload);
        setSpark((current) => {
          if (!current) return current;
          if (
            current.partnerName &&
            payload.partner?.display_name &&
            current.partnerName !== payload.partner.display_name
          ) {
            return current;
          }
          return {
            ...current,
            connectionState: "connected",
            connectionId: payload.connection_id,
          };
        });
        setKeepUi((current) =>
          current.status === "idle"
            ? current
            : { ...current, status: "connected" },
        );
        return;
      }

      if (
        frame.type === "game.invited" ||
        frame.type === "game.started" ||
        frame.type === "game.state"
      ) {
        const payload = frame.payload as unknown as GameView;
        setGame(payload);
        applyDoodleView(payload);
        setGameError(null);
        setGameNudge((current) =>
          current && current.gameId === payload.game_id ? current : null,
        );
        if (frame.type !== "game.state") setGameResult(null);
        return;
      }

      if (frame.type === "game.result") {
        const payload = frame.payload as unknown as GameResultPayload;
        setGame(payload);
        applyDoodleView(payload);
        setGameResult(payload);
        setGameError(null);
        return;
      }

      if (frame.type === "game.doodle.live") {
        const payload = frame.payload as unknown as DoodleLiveEvent;
        setDoodleChunks((current) => {
          const next = [...current, payload];
          // A long stroke on a slow pointer must not grow without bound. The
          // committed stroke is the durable copy; chunks are only a preview.
          return next.length > 600 ? next.slice(-450) : next;
        });
        return;
      }

      if (frame.type === "game.doodle.stroke") {
        const payload = frame.payload as unknown as DoodleStrokeEvent;
        const stroke: DoodleStroke = {
          id: payload.stroke_id,
          color: payload.color,
          width: payload.width,
          tool: payload.tool,
          points: payload.points,
        };
        setDoodleStrokes((current) =>
          current.some((item) => item.id === stroke.id)
            ? current
            : [...current, stroke],
        );
        setDoodleChunks((current) =>
          current.filter((item) => item.stroke_id !== stroke.id),
        );
        return;
      }

      if (frame.type === "game.doodle.undo") {
        const payload = frame.payload as unknown as DoodleUndoEvent;
        setDoodleStrokes((current) =>
          current.filter((item) => item.id !== payload.stroke_id),
        );
        setDoodleChunks((current) =>
          current.filter((item) => item.stroke_id !== payload.stroke_id),
        );
        return;
      }

      if (frame.type === "game.doodle.clear") {
        setDoodleStrokes([]);
        setDoodleChunks([]);
        return;
      }

      if (frame.type === "game.doodle.word") {
        setDoodleWord(frame.payload as unknown as DoodleWordEvent);
        return;
      }

      if (frame.type === "game.nudged") {
        const payload = frame.payload as {
          game_id?: string;
          by_session_id?: string;
        };
        if (!payload.game_id || !payload.by_session_id) return;
        setGameNudge({
          gameId: payload.game_id,
          bySessionId: payload.by_session_id,
          receivedAt: Date.now(),
        });
        if (nudgeClearTimer.current !== null) {
          window.clearTimeout(nudgeClearTimer.current);
        }
        nudgeClearTimer.current = window.setTimeout(() => {
          setGameNudge(null);
          nudgeClearTimer.current = null;
        }, 6000);
        return;
      }

      if (frame.type === "error") {
        const payload = frame.payload as unknown as ErrorPayload;
        if (payload.code?.startsWith("GAME_")) {
          setGameError(payload.message ?? "That game action didn't work.");
          return;
        }
        const ratingError =
          payload.code === "RATING_NOT_ELIGIBLE" ||
          (payload.code === "RATE_LIMITED" &&
            payload.details?.reason === "daily_limit");
        if (ratingError) {
          setRating((current) => ({
            ...current,
            status: "error",
            message: payload.message ?? "This note could not be sent.",
          }));
          return;
        }
        setError({
          code: payload.code ?? "INTERNAL",
          message: payload.message ?? "Something went wrong.",
          retryable: Boolean(payload.retryable),
          retryAfterMs: payload.retry_after_ms,
        });
        if (payload.code === "CONSENT_REQUIRED") {
          pendingJoin.current = false;
          setQueue(null);
          setSearchStartedAt(null);
          onConsentRequiredRef.current();
        }
        if (payload.code === "NOT_IN_QUEUE") {
          pendingJoin.current = false;
          setQueue(null);
          setSearchStartedAt(null);
        }
        if (payload.code === "NOT_AUTHENTICATED" || payload.code === "UNAUTHORIZED") {
          onSessionInvalidRef.current();
        }
        return;
      }

      if (frame.type === "session.replaced") {
        return;
      }
    },
    [applyDoodleView, applyMatch, clearTypingTimers, sendFrame, updateConnection],
  );

  const connect = useCallback(() => {
    if (!enabledRef.current) return;
    const existing = wsRef.current;
    if (
      existing &&
      (existing.readyState === WebSocket.OPEN ||
        existing.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    closedByUs.current = false;
    clearReconnect();
    readyRef.current = false;
    sequence.current = 0;
    updateConnection(attempts.current > 0 ? "reconnecting" : "connecting");

    let socket: WebSocket;
    try {
      socket = new WebSocket(socketUrl());
    } catch {
      updateConnection("offline");
      return;
    }
    wsRef.current = socket;

    socket.onopen = () => {
      if (wsRef.current !== socket) return;
      updateConnection("open");
      sendFrame("hello", { client_version: "1.0" });
      stopPing();
      pingTimer.current = window.setInterval(() => {
        sendFrame("ping");
      }, PING_INTERVAL_MS);
    };

    socket.onmessage = (event) => {
      if (wsRef.current !== socket) return;
      handleFrame(event);
    };

    socket.onclose = (event) => {
      if (wsRef.current !== socket) return;
      wsRef.current = null;
      readyRef.current = false;
      stopPing();
      if (closedByUs.current || !enabledRef.current) {
        updateConnection("closed");
        return;
      }
      if (event.code === 4005) {
        updateConnection("replaced");
        return;
      }
      if (event.code === 4002) {
        updateConnection("invalid");
        onSessionInvalidRef.current();
        return;
      }
      if (event.code === 4006) {
        updateConnection("closed");
        setError({
          code: "PROTOCOL",
          message: "The chat connection hit a protocol problem. Reconnect to continue.",
          retryable: true,
        });
        return;
      }
      if (!navigator.onLine) {
        updateConnection("offline");
        return;
      }
      updateConnection("reconnecting");
      const delay =
        Math.min(1000 * 2 ** attempts.current, MAX_RECONNECT_MS) +
        Math.random() * 400;
      attempts.current += 1;
      reconnectTimer.current = window.setTimeout(() => {
        connectRef.current();
      }, delay);
    };

    socket.onerror = () => {
      // The close event that follows carries the code we actually care about.
    };
  }, [clearReconnect, handleFrame, sendFrame, stopPing, updateConnection]);

  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    if (!enabled) {
      enabledRef.current = false;
      closedByUs.current = true;
      clearReconnect();
      stopPing();
      clearTypingTimers();
      const socket = wsRef.current;
      wsRef.current = null;
      readyRef.current = false;
      pendingJoin.current = false;
      attempts.current = 0;
      socket?.close(1000, "Session paused");
      updateConnection("idle");
      setMatch(null);
      matchRef.current = null;
      setQueue(null);
      setMessages([]);
      setEnded(null);
      setRating({ status: "idle", tags: [] });
      setSpark(null);
      setKeepUi({ status: "idle" });
      setPresence(null);
      setPartnerTyping(false);
      setError(null);
      setSearchStartedAt(null);
      setGame(null);
      applyDoodleView(null);
      setGameResult(null);
      setGameError(null);
      setGameNudge(null);
      if (nudgeClearTimer.current !== null) {
        window.clearTimeout(nudgeClearTimer.current);
        nudgeClearTimer.current = null;
      }
      return;
    }

    enabledRef.current = true;
    connect();

    return () => {
      closedByUs.current = true;
      clearReconnect();
      stopPing();
      clearTypingTimers();
      if (nudgeClearTimer.current !== null) {
        window.clearTimeout(nudgeClearTimer.current);
        nudgeClearTimer.current = null;
      }
      const socket = wsRef.current;
      wsRef.current = null;
      readyRef.current = false;
      socket?.close(1000, "Leaving");
    };
  }, [
    enabled,
    connect,
    clearReconnect,
    clearTypingTimers,
    stopPing,
    updateConnection,
    applyDoodleView,
  ]);

  useEffect(() => {
    const onOffline = () => {
      if (!enabledRef.current) return;
      updateConnection("offline");
      clearReconnect();
      stopPing();
      const socket = wsRef.current;
      wsRef.current = null;
      readyRef.current = false;
      socket?.close();
    };

    const onOnline = () => {
      if (!enabledRef.current) return;
      if (!wsRef.current) {
        attempts.current = 0;
        connectRef.current();
      }
    };

    const onVisibility = () => {
      if (
        document.visibilityState === "visible" &&
        enabledRef.current &&
        !wsRef.current
      ) {
        connectRef.current();
      }
    };

    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [clearReconnect, stopPing, updateConnection]);

  const joinQueue = useCallback(() => {
    pendingJoin.current = true;
    setError(null);
    setEnded(null);
    setRating({ status: "idle", tags: [] });
    setKeepUi({ status: "idle" });
    setMessages([]);
    setMatch(null);
    matchRef.current = null;
    setPresence(null);
    setPartnerTyping(false);
    setGame(null);
    applyDoodleView(null);
    setGameResult(null);
    setGameError(null);
    setGameNudge(null);
    clearTypingTimers();
    const now = new Date().toISOString();
    setSearchStartedAt((current) => current ?? now);
    if (readyRef.current) {
      sendFrame("queue.join");
    }
  }, [applyDoodleView, clearTypingTimers, sendFrame]);

  const leaveQueue = useCallback(() => {
    pendingJoin.current = false;
    setQueue(null);
    setSearchStartedAt(null);
    if (readyRef.current) sendFrame("queue.leave");
  }, [sendFrame]);

  const sendMessage = useCallback(
    (body: string) => {
      const cleaned = body.trim();
      if (!matchRef.current || !cleaned || cleaned.length > 800) return false;
      const clientMsgId = newClientId();
      const optimistic: ChatMessage = {
        key: `local-${clientMsgId}`,
        clientMsgId,
        sender: "you",
        body: cleaned,
        ts: new Date().toISOString(),
        pending: true,
      };
      setMessages((current) => [...current, optimistic]);
      const sent = sendFrame("chat.message", {
        client_msg_id: clientMsgId,
        body: cleaned,
      });
      if (!sent) {
        setMessages((current) =>
          current.map((message) =>
            message.clientMsgId === clientMsgId
              ? { ...message, pending: false, failed: true }
              : message,
          ),
        );
      }
      return sent;
    },
    [sendFrame],
  );

  const notifyTyping = useCallback(() => {
    if (!matchRef.current) return;
    const now = Date.now();
    if (now - lastTypingSent.current > TYPING_THROTTLE_MS) {
      if (sendFrame("chat.typing", { is_typing: true })) {
        lastTypingSent.current = now;
        typingActive.current = true;
      }
    }
    if (typingStopTimer.current !== null) {
      window.clearTimeout(typingStopTimer.current);
    }
    typingStopTimer.current = window.setTimeout(() => {
      if (typingActive.current) {
        typingActive.current = false;
        lastTypingSent.current = 0;
        sendFrame("chat.typing", { is_typing: false });
      }
    }, TYPING_STOP_MS);
  }, [sendFrame]);

  const endChat = useCallback(() => {
    if (!matchRef.current) return false;
    return sendFrame("chat.end", { reason: "leave" });
  }, [sendFrame]);

  const report = useCallback(
    (category: ReportCategory, note: string, block: boolean) => {
      if (!matchRef.current) return false;
      return sendFrame("chat.report", {
        category,
        note: note.trim() ? note.trim() : null,
        block,
      });
    },
    [sendFrame],
  );

  const blockPartner = useCallback(() => {
    if (!matchRef.current) return false;
    return sendFrame("chat.block", {});
  }, [sendFrame]);

  const inviteGame = useCallback(
    (gameType: GameType = "connect4", tone?: TodTone) => {
      if (!matchRef.current) return false;
      setGameError(null);
      setGameNudge(null);
      return sendFrame(
        "game.invite",
        tone ? { game: gameType, tone } : { game: gameType },
      );
    },
    [sendFrame],
  );

  const acceptGame = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.accept", { game_id: gameId });
    },
    [sendFrame],
  );

  const declineGame = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.decline", { game_id: gameId });
    },
    [sendFrame],
  );

  const moveGame = useCallback(
    (gameId: string, column: number) => {
      setGameError(null);
      return sendFrame("game.move", { game_id: gameId, column });
    },
    [sendFrame],
  );

  const moveTicTacToe = useCallback(
    (gameId: string, cell: number) => {
      setGameError(null);
      return sendFrame("game.cell", { game_id: gameId, cell });
    },
    [sendFrame],
  );

  const sendDoodleLive = useCallback(
    (
      gameId: string,
      round: number,
      stroke: DoodleStrokeInput,
      seq: number,
    ) => {
      // High-frequency and transient: no error clearing or state churn here.
      return sendFrame("game.doodle.live", {
        game_id: gameId,
        round,
        ...stroke,
        seq,
      });
    },
    [sendFrame],
  );

  const sendDoodleStroke = useCallback(
    (gameId: string, round: number, stroke: DoodleStrokeInput) => {
      return sendFrame("game.doodle.stroke", {
        game_id: gameId,
        round,
        ...stroke,
      });
    },
    [sendFrame],
  );

  const doodleUndo = useCallback(
    (gameId: string, round: number) => {
      setGameError(null);
      return sendFrame("game.doodle.undo", { game_id: gameId, round });
    },
    [sendFrame],
  );

  const doodleClear = useCallback(
    (gameId: string, round: number) => {
      setGameError(null);
      return sendFrame("game.doodle.clear", { game_id: gameId, round });
    },
    [sendFrame],
  );

  const doodleGuess = useCallback(
    (gameId: string, round: number, text: string) => {
      setGameError(null);
      return sendFrame("game.doodle.guess", {
        game_id: gameId,
        round,
        text,
      });
    },
    [sendFrame],
  );

  const doodleSkip = useCallback(
    (gameId: string, round: number) => {
      setGameError(null);
      return sendFrame("game.doodle.skip", { game_id: gameId, round });
    },
    [sendFrame],
  );

  const doodleNext = useCallback(
    (gameId: string, round: number) => {
      setGameError(null);
      return sendFrame("game.doodle.next", { game_id: gameId, round });
    },
    [sendFrame],
  );

  const doodlePeek = useCallback(
    (gameId: string, round: number) => {
      return sendFrame("game.doodle.peek", { game_id: gameId, round });
    },
    [sendFrame],
  );

  const drawCard = useCallback(
    (gameId: string, mode: TodMode) => {
      setGameError(null);
      return sendFrame("game.draw", { game_id: gameId, mode });
    },
    [sendFrame],
  );

  const voteFormat = useCallback(
    (gameId: string, format: TodFormat) => {
      setGameError(null);
      return sendFrame("game.vote", { game_id: gameId, format });
    },
    [sendFrame],
  );

  const resolveVote = useCallback(
    (gameId: string) => {
      return sendFrame("game.resolve", { game_id: gameId });
    },
    [sendFrame],
  );

  const submitFlag = useCallback(
    (gameId: string, choice: RgfChoice) => {
      setGameError(null);
      return sendFrame("game.flag", { game_id: gameId, choice });
    },
    [sendFrame],
  );

  const writeStatements = useCallback(
    (gameId: string, statements: string[]) => {
      setGameError(null);
      return sendFrame("game.write", { game_id: gameId, statements });
    },
    [sendFrame],
  );

  const guessStatement = useCallback(
    (gameId: string, statementId: string) => {
      setGameError(null);
      return sendFrame("game.guess", {
        game_id: gameId,
        statement_id: statementId,
      });
    },
    [sendFrame],
  );

  const answerNhie = useCallback(
    (gameId: string, answer: NhieAnswer) => {
      setGameError(null);
      return sendFrame("game.nhie.answer", { game_id: gameId, answer });
    },
    [sendFrame],
  );

  const nextNhie = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.nhie.next", { game_id: gameId });
    },
    [sendFrame],
  );

  const chooseCard = useCallback(
    (
      gameId: string,
      choice: { promptId?: string; customText?: string },
    ) => {
      setGameError(null);
      return sendFrame("game.choose", {
        game_id: gameId,
        ...(choice.promptId
          ? { prompt_id: choice.promptId }
          : { custom_text: choice.customText }),
      });
    },
    [sendFrame],
  );

  const answerPrompt = useCallback(
    (gameId: string, text: string) => {
      setGameError(null);
      return sendFrame("game.answer", { game_id: gameId, text });
    },
    [sendFrame],
  );

  const passRound = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.pass", { game_id: gameId });
    },
    [sendFrame],
  );

  const unoMode = useCallback(
    (gameId: string, mode: UnoMode) => {
      setGameError(null);
      return sendFrame("game.uno.mode", { game_id: gameId, mode });
    },
    [sendFrame],
  );

  const unoPlay = useCallback(
    (gameId: string, cardId: string, color?: string) => {
      setGameError(null);
      return sendFrame("game.uno.play", {
        game_id: gameId,
        card_id: cardId,
        ...(color ? { color } : {}),
      });
    },
    [sendFrame],
  );

  const unoDraw = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.uno.draw", { game_id: gameId });
    },
    [sendFrame],
  );

  const unoPass = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.uno.pass", { game_id: gameId });
    },
    [sendFrame],
  );

  const nudgeGame = useCallback(
    (gameId: string) => {
      setGameError(null);
      return sendFrame("game.nudge", { game_id: gameId });
    },
    [sendFrame],
  );

  const leaveGame = useCallback(
    (gameId: string) => {
      setGameError(null);
      if (nudgeClearTimer.current !== null) {
        window.clearTimeout(nudgeClearTimer.current);
        nudgeClearTimer.current = null;
      }
      setGameNudge(null);
      return sendFrame("game.leave", { game_id: gameId });
    },
    [sendFrame],
  );

  const clearGameError = useCallback(() => setGameError(null), []);

  const rateChat = useCallback(
    (verdict: VibeVerdict, tags: string[]) => {
      if (!ended?.matchId) return false;
      setRating({ status: "sending", verdict, tags });
      const sent = sendFrame("vibe.rate", {
        match_id: ended.matchId,
        verdict,
        tags,
      });
      if (!sent) {
        setRating({
          status: "error",
          verdict,
          tags,
          message: "Reconnect before sending a private note.",
        });
      }
      return sent;
    },
    [ended?.matchId, sendFrame],
  );

  const keepSpark = useCallback(async (matchId: string) => {
    setKeepUi({ status: "sending", matchId });
    try {
      const result = await api.keepConnection(matchId);
      if (result.state === "open") {
        setKeepUi({
          status: "error",
          matchId,
          message: result.message ?? "This Spark can't be kept right now.",
        });
        return result;
      }
      const status = result.state === "connected" ? "connected" : "keeping";
      setKeepUi({ status, matchId });
      setSpark((current) => {
        if (!current || current.matchId !== matchId) return current;
        return {
          ...current,
          connectionState: result.state,
          connectionId: result.connection_id ?? current.connectionId,
        };
      });
      return result;
    } catch (error) {
      setKeepUi({ status: "error", matchId, message: messageFor(error) });
      return null;
    }
  }, []);

  const resetSparkKeep = useCallback((matchId: string) => {
    // Withdrawing a private keep returns the Spark to "open" without removing
    // the Spark itself. The other person is never told either way.
    setSpark((current) => {
      if (!current || current.matchId !== matchId) return current;
      return { ...current, connectionState: "open", connectionId: null };
    });
    setKeepUi((current) =>
      current.matchId === matchId ? { status: "idle" } : current,
    );
  }, []);

  const dismissEnded = useCallback(() => {
    setEnded(null);
    setSpark(null);
    setRating({ status: "idle", tags: [] });
    setKeepUi({ status: "idle" });
  }, []);

  const reconnectNow = useCallback(() => {
    attempts.current = 0;
    closedByUs.current = false;
    clearReconnect();
    const socket = wsRef.current;
    wsRef.current = null;
    readyRef.current = false;
    socket?.close();
    connectRef.current();
  }, [clearReconnect]);

  const clearError = useCallback(() => setError(null), []);

  return {
    connection,
    queue,
    match,
    messages,
    ended,
    rating,
    spark,
    keepUi,
    connectionReady,
    selfId,
    game,
    gameResult,
    gameError,
    gameNudge,
    doodleChunks,
    doodleStrokes,
    doodleWord,
    presence,
    partnerTyping,
    error,
    searchStartedAt,
    joinQueue,
    leaveQueue,
    sendMessage,
    notifyTyping,
    stopTyping,
    endChat,
    report,
    blockPartner,
    inviteGame,
    acceptGame,
    declineGame,
    moveGame,
    moveTicTacToe,
    sendDoodleLive,
    sendDoodleStroke,
    doodleUndo,
    doodleClear,
    doodleGuess,
    doodleSkip,
    doodleNext,
    doodlePeek,
    drawCard,
    voteFormat,
    resolveVote,
    submitFlag,
    writeStatements,
    guessStatement,
    answerNhie,
    nextNhie,
    chooseCard,
    answerPrompt,
    passRound,
    unoMode,
    unoPlay,
    unoDraw,
    unoPass,
    nudgeGame,
    leaveGame,
    clearGameError,
    rateChat,
    keepSpark,
    resetSparkKeep,
    dismissEnded,
    reconnectNow,
    clearError,
  };
}

export type ChatSocket = ReturnType<typeof useChatSocket>;
