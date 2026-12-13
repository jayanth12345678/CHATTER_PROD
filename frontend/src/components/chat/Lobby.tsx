import {
  ArrowUpRight,
  BellRing,
  DoorOpen,
  Flame,
  Lock,
  ShieldCheck,
  Sparkles,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { sparkExpiryLabel } from "../../lib/chatCopy";
import type {
  SavedConnection,
  SparkNotice,
  StampView,
} from "../../lib/types";
import { StatsRow } from "../StatsRow";
import { useStats } from "../../hooks/useStats";
import { Radar } from "./Radar";

function streakLabel(connection: SavedConnection): string {
  if (connection.streak_days <= 0) return "New connection";
  const days = `${connection.streak_days}-day streak`;
  return connection.streak_today ? `${days} · talked today` : days;
}

export function Lobby({
  displayName,
  onStart,
  starting,
  stamps,
  spark,
  connections = [],
  ringingId,
  keepingSpark,
  withdrawingSpark,
  matchingEnabled = true,
  connectionsEnabled = true,
  onRing,
  onRemove,
  onSafety,
  onKeep,
  onWithdraw,
}: {
  displayName: string;
  onStart: () => void;
  starting: boolean;
  stamps?: StampView[];
  spark?: SparkNotice | null;
  connections?: SavedConnection[];
  ringingId?: string | null;
  keepingSpark?: boolean;
  withdrawingSpark?: boolean;
  matchingEnabled?: boolean;
  connectionsEnabled?: boolean;
  onRing?: (connectionId: string) => void;
  onRemove?: (connection: SavedConnection) => void;
  onSafety?: (connection: SavedConnection) => void;
  onKeep?: (matchId: string) => void;
  onWithdraw?: () => void;
}) {
  const { stats } = useStats();
  const sparkState = spark?.connectionState ?? "open";

  return (
    <section className="lobby" aria-labelledby="lobby-title">
      <div className="lobby-copy">
        <span className="eyebrow">
          <span className="eyebrow-dot" aria-hidden />
          You're in, {displayName}
        </span>
        <h1 id="lobby-title">
          One click.
          <br />
          One <span className="hl display-accent">stranger</span>.
        </h1>
        <p>
          The queue introduces two adults, one conversation at a time. No
          profiles, no browsing — just a conversation either of you can end at
          any moment.
        </p>
        <div className="lobby-actions">
          <button
            type="button"
            className="btn btn-primary btn-lg"
            onClick={onStart}
            disabled={starting || !matchingEnabled}
          >
            {!matchingEnabled
              ? "Matching is paused"
              : starting
                ? "Opening the queue…"
                : "Meet a stranger"}
            {starting || !matchingEnabled ? null : (
              <ArrowUpRight size={18} aria-hidden />
            )}
          </button>
          <span className="lobby-wait mono">
            {matchingEnabled
              ? "Usually quick when people are online"
              : "Safety actions still work while matching is paused."}
          </span>
        </div>
        <ul className="lobby-trust">
          <li>
            <ShieldCheck size={14} aria-hidden /> 18+ only
          </li>
          <li>
            <Lock size={14} aria-hidden /> No account
          </li>
          <li>
            <DoorOpen size={14} aria-hidden /> Leave anytime
          </li>
        </ul>

        {stamps && stamps.length > 0 ? (
          <div className="vibe-shelf" aria-label="Your private stamps">
            <span className="mono">Your private stamps</span>
            <div className="vibe-stamp-list">
              {stamps.map((stamp) => (
                <span key={stamp.tag} className="vibe-stamp">
                  {stamp.label}
                  <b>{stamp.count}</b>
                </span>
              ))}
            </div>
          </div>
        ) : null}

        {spark ? (
          <div className="vibe-shelf vibe-shelf-spark" role="status">
            <Sparkles size={13} aria-hidden />
            <span>
              A Spark with <strong>{spark.partnerName ?? "your last match"}</strong>.
              You both said yes.
            </span>
            <span className="mono">
              Private · {sparkExpiryLabel(spark.expiresAt)}
            </span>
            {sparkState === "open" ? (
              <button
                type="button"
                className="keep-inline"
                onClick={() => onKeep?.(spark.matchId)}
                disabled={!onKeep || keepingSpark || !connectionsEnabled}
              >
                {!connectionsEnabled
                  ? "Connections paused"
                  : keepingSpark
                    ? "Keeping…"
                    : "Keep connection"}
              </button>
            ) : sparkState === "keeping" ? (
              <span className="keep-inline-note">
                <span>
                  Kept privately. It becomes a connection if they keep it too.
                </span>
                {onWithdraw ? (
                  <button
                    type="button"
                    className="text-button keep-withdraw"
                    onClick={onWithdraw}
                    disabled={withdrawingSpark}
                  >
                    {withdrawingSpark ? "Withdrawing…" : "Withdraw"}
                  </button>
                ) : null}
              </span>
            ) : (
              <span className="keep-inline-note">
                Connection saved. Ring them below.
              </span>
            )}
          </div>
        ) : null}

        {connections.length > 0 ? (
          <div className="connections-shelf" aria-label="Your saved connections">
            <div className="connections-head">
              <span className="mono">
                Your connections <b>{connections.length}</b>
              </span>
              <span className="mono">Ring when they're online</span>
            </div>
            <ul className="connection-list">
              {connections.map((connection) => (
                <li className="connection-row" key={connection.id}>
                  <i
                    className={`connection-presence${
                      connection.online ? " is-online" : ""
                    }`}
                    aria-hidden
                  />
                  <span className="connection-who">
                    <strong>{connection.partner_name}</strong>
                    <span className="connection-meta">
                      <Flame size={10} aria-hidden />
                      {streakLabel(connection)}
                    </span>
                  </span>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm connection-ring"
                    disabled={
                      !connection.online ||
                      ringingId === connection.id ||
                      !connectionsEnabled
                    }
                    title={
                      !connectionsEnabled
                        ? "Connections are paused right now"
                        : connection.online
                          ? `Open a private room with ${connection.partner_name}`
                          : `${connection.partner_name} is away right now`
                    }
                    onClick={() => onRing?.(connection.id)}
                  >
                    <BellRing size={13} aria-hidden />
                    {ringingId === connection.id
                      ? "Ringing…"
                      : !connectionsEnabled
                        ? "Paused"
                        : connection.online
                          ? "Ring"
                          : "Away"}
                  </button>
                  <button
                    type="button"
                    className="text-button connection-safety"
                    aria-label={`Report or block connection with ${connection.partner_name}`}
                    title="Report or block"
                    onClick={() => onSafety?.(connection)}
                  >
                    <ShieldCheck size={13} aria-hidden />
                  </button>
                  <button
                    type="button"
                    className="text-button connection-remove"
                    aria-label={`Remove connection with ${connection.partner_name}`}
                    title="Remove connection"
                    onClick={() => onRemove?.(connection)}
                  >
                    <X size={13} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
            <p className="connections-note">
              Saved to this anonymous session. Signing out removes them.
            </p>
          </div>
        ) : null}
      </div>

      <div className="lobby-visual">
        <div className="radar-panel">
          <span className="sticker radar-sticker">
            <Sparkles size={12} aria-hidden /> Queue open
          </span>
          <Radar />
          <div className="radar-caption">
            <span className="mono">One conversation at a time</span>
          </div>
          <div className="lobby-ticket">
            <span className="lobby-ticket-mark" aria-hidden>
              <Ticket size={17} />
            </span>
            <div>
              <span className="mono">Admit one</span>
              <strong>A stranger</strong>
              <span>Valid until either of you leaves.</span>
            </div>
            <span className="lobby-ticket-stub mono">18+</span>
          </div>
        </div>
        <div className="lobby-stats">
          <span className="mono">
            <Users size={12} aria-hidden /> Right now
          </span>
          <StatsRow stats={stats} variant="chips" />
        </div>
      </div>
    </section>
  );
}
