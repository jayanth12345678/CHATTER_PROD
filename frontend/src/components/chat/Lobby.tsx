import {
  ArrowUpRight,
  DoorOpen,
  Lock,
  ShieldCheck,
  Sparkles,
  Ticket,
  Users,
} from "lucide-react";
import { sparkExpiryLabel } from "../../lib/chatCopy";
import type { SparkNotice, StampView } from "../../lib/types";
import { StatsRow } from "../StatsRow";
import { useStats } from "../../hooks/useStats";
import { Radar } from "./Radar";

export function Lobby({
  displayName,
  onStart,
  starting,
  stamps,
  spark,
}: {
  displayName: string;
  onStart: () => void;
  starting: boolean;
  stamps?: StampView[];
  spark?: SparkNotice | null;
}) {
  const { stats } = useStats();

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
          One <span className="hl serif-italic">stranger</span>.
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
            disabled={starting}
          >
            {starting ? "Opening the queue…" : "Meet a stranger"}
            {starting ? null : <ArrowUpRight size={18} aria-hidden />}
          </button>
          <span className="lobby-wait mono">
            Usually quick when people are online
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
