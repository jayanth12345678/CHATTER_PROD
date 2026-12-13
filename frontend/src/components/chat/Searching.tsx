import {
  ArrowLeft,
  Clock3,
  LoaderCircle,
  Sparkles,
  Users,
  Wifi,
} from "lucide-react";
import { useEffect, useState } from "react";
import { formatCount, formatDuration } from "../../lib/format";
import type { QueueState } from "../../lib/types";
import { useElapsedSeconds } from "../../hooks/useElapsedSeconds";
import { Radar } from "./Radar";

const TIPS = [
  "Ask about something small: a snack, a song, a recent walk.",
  "A one-line opener beats a perfect one. “Hi” genuinely counts.",
  "Skip identifying details for now: full names, workplaces, addresses.",
  "You can leave without explaining yourself. That is the whole point.",
  "The stranger is probably just as unsure as you are.",
];

export function Searching({
  queue,
  startedAt,
  onCancel,
}: {
  queue: QueueState | null;
  startedAt: string | null;
  onCancel: () => void;
}) {
  const elapsed = useElapsedSeconds(startedAt);
  const [tipIndex, setTipIndex] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTipIndex((current) => (current + 1) % TIPS.length);
    }, 6000);
    return () => window.clearInterval(timer);
  }, []);

  const position = queue?.position ?? 0;
  const online = queue?.onlineCount ?? 0;

  return (
    <section className="searching" aria-labelledby="search-title">
      <div className="searching-copy">
        <span className="eyebrow searching-eyebrow">
          <LoaderCircle size={13} className="spin" aria-hidden />
          Matching in progress
        </span>
        <h1 id="search-title">
          Looking for someone
          <br />
          <span className="display-accent">on your wavelength.</span>
        </h1>
        <p>
          We pair people from the queue, one conversation at a time. You can
          cancel at any time — no chat is created until you match.
        </p>

        <dl className="search-status" aria-label="Matchmaking status">
          <div>
            <dt>
              <Users size={12} aria-hidden /> In line
            </dt>
            <dd>{position > 1 ? `#${position}` : "Next up"}</dd>
          </div>
          <div>
            <dt>
              <Clock3 size={12} aria-hidden /> Waiting
            </dt>
            <dd>{formatDuration(elapsed)}</dd>
          </div>
          <div>
            <dt>
              <Wifi size={12} aria-hidden /> Online
            </dt>
            <dd>{formatCount(online)}</dd>
          </div>
        </dl>
        <p className="visually-hidden" role="status">
          {position > 1
            ? `Searching. You are number ${position} in line.`
            : "Searching. You are next in line."}
        </p>

        <div className="search-actions">
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            <ArrowLeft size={16} aria-hidden />
            Cancel search
          </button>
          <span className="mono">No profiles</span>
        </div>
      </div>

      <div className="searching-visual">
        <div className="radar-panel search-panel">
          <Radar active />
          <div className="search-scan" aria-hidden />
          <div className="radar-caption">
            <span className="mono">Listening for a stranger…</span>
          </div>
        </div>
        <div className="tip-card">
          <span className="tip-kicker mono">
            <Sparkles size={12} aria-hidden />
            While you wait
          </span>
          <p key={tipIndex}>{TIPS[tipIndex]}</p>
          <div className="tip-dots" aria-hidden>
            {TIPS.map((tip, index) => (
              <i key={tip} className={index === tipIndex ? "is-active" : ""} />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
