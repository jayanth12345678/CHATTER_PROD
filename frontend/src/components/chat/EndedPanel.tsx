import {
  Ban,
  Check,
  CloudOff,
  DoorOpen,
  HandHeart,
  Link2,
  ServerCrash,
  ShieldCheck,
  Sparkles,
  TimerOff,
  Users,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { endedCopy } from "../../lib/chatCopy";
import { STAMP_OPTIONS, VERDICT_OPTIONS, stampLabel } from "../../lib/stamps";
import type {
  EndedState,
  KeepUiState,
  RatingUiState,
  SparkNotice,
  VibeVerdict,
} from "../../lib/types";
import { Avatar } from "../Avatar";

const END_ICONS = {
  reported: ShieldCheck,
  blocked: Ban,
  partner_lost: CloudOff,
  timeout: TimerOff,
  shutdown: ServerCrash,
  left: HandHeart,
} as const;

export function EndedPanel({
  ended,
  rating,
  spark,
  keep,
  onRate,
  onKeep,
  onWithdraw,
  onFindAgain,
  onBackToLobby,
  onHome,
}: {
  ended: EndedState;
  rating: RatingUiState;
  spark: SparkNotice | null;
  keep: KeepUiState;
  onRate: (verdict: VibeVerdict, tags: string[]) => boolean;
  onKeep: () => void;
  onWithdraw?: () => void;
  onFindAgain: () => void;
  onBackToLobby: () => void;
  onHome: () => void;
}) {
  const copy = endedCopy(ended);
  const Icon = END_ICONS[ended.reason] ?? DoorOpen;
  const reported = ended.reason === "reported";
  const fromConnection = ended.fromConnection === true;
  const [verdict, setVerdict] = useState<VibeVerdict | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [dismissed, setDismissed] = useState(false);

  const sparkKeep: KeepUiState | null =
    spark && keep.matchId === spark.matchId && keep.status !== "idle" && keep.status !== "error"
      ? keep
      : null;
  const connectionState =
    sparkKeep?.status === "connected"
      ? "connected"
      : sparkKeep?.status === "keeping"
        ? "keeping"
        : spark?.connectionState ?? "open";
  const keeping = keep.status === "sending" && keep.matchId === spark?.matchId;

  const showRatingForm =
    ended.ratingEligible === true &&
    !dismissed &&
    rating.status !== "sent" &&
    !spark;

  const toggleTag = (tag: string) => {
    setTags((current) => {
      if (current.includes(tag)) {
        return current.filter((item) => item !== tag);
      }
      if (current.length >= 2) return current;
      return [...current, tag];
    });
  };

  return (
    <section className={`ended-panel ended-${copy.tone}`} aria-labelledby="ended-title">
      <span className={`ended-mark ended-mark-${copy.tone}`} aria-hidden>
        <Icon size={30} />
      </span>
      <span className="eyebrow">Chat closed</span>
      <h1 id="ended-title">{copy.title}</h1>
      <p>{copy.body}</p>

      {ended.partnerName ? (
        <div className="ended-partner">
          <Avatar name={ended.partnerName} size="sm" />
          <span>
            You were talking to <strong>{ended.partnerName}</strong>
          </span>
        </div>
      ) : null}

      {reported && ended.by === "you" ? (
        <div className="ended-receipt">
          <ShieldCheck size={15} aria-hidden />
          Report received privately. A human can review it.
        </div>
      ) : null}

      {spark ? (
        <div className="spark-reveal" role="status" aria-live="polite">
          <span className="spark-mark" aria-hidden>
            <Sparkles size={21} />
          </span>
          <div>
            <span className="eyebrow">A Spark</span>
            <h2>You both said yes.</h2>
            <p>
              {spark.partnerName ? (
                <>
                  You and <strong>{spark.partnerName}</strong> would talk again.
                </>
              ) : (
                "You both would talk again."
              )}{" "}
              Only the two of you see it. Keep the connection to ring each other
              for a private room, any time you're both around.
            </p>

            {connectionState === "connected" ? (
              <div className="spark-keep is-done">
                <span>
                  <Check size={14} aria-hidden />
                  Connection saved.
                </span>
                <button
                  type="button"
                  className="text-button"
                  onClick={onBackToLobby}
                >
                  See connections
                </button>
              </div>
            ) : connectionState === "keeping" ? (
              <div className="spark-keep is-waiting">
                <Link2 size={14} aria-hidden />
                <span>
                  Kept privately. If they keep it too, it becomes a connection.
                </span>
                {onWithdraw ? (
                  <button type="button" className="text-button" onClick={onWithdraw}>
                    Withdraw
                  </button>
                ) : null}
              </div>
            ) : (
              <div className="spark-keep">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={onKeep}
                  disabled={keeping}
                >
                  <Link2 size={14} aria-hidden />
                  {keeping ? "Keeping…" : "Keep connection"}
                </button>
                {keep.status === "error" && keep.matchId === spark.matchId ? (
                  <p className="spark-keep-error" role="alert">
                    {keep.message}
                  </p>
                ) : null}
              </div>
            )}
          </div>
        </div>
      ) : null}

      <div className="ended-actions">
        {fromConnection ? (
          <button
            type="button"
            className="btn btn-primary"
            onClick={onBackToLobby}
          >
            <DoorOpen size={16} aria-hidden />
            Back to lobby
          </button>
        ) : (
          <button type="button" className="btn btn-primary" onClick={onFindAgain}>
            <Users size={16} aria-hidden />
            Meet someone new
            <Sparkles size={14} aria-hidden />
          </button>
        )}
        <button type="button" className="btn btn-ghost" onClick={onHome}>
          Done for now
        </button>
      </div>

      {showRatingForm ? (
        <form
          className="rating-card"
          aria-labelledby="rating-title"
          onSubmit={(event) => {
            event.preventDefault();
            if (verdict) onRate(verdict, tags);
          }}
        >
          <div className="rating-head">
            <div>
              <span className="eyebrow">Optional · private</span>
              <h2 id="rating-title">Would you talk again?</h2>
            </div>
            <button
              type="button"
              className="text-button rating-dismiss"
              onClick={() => setDismissed(true)}
            >
              Not now
            </button>
          </div>

          <p className="rating-privacy">
            Private. They only find out if you both said yes.
          </p>

          <div
            className="rating-verdicts"
            role="group"
            aria-label="Would you talk again?"
          >
            {VERDICT_OPTIONS.map((option) => (
              <button
                key={option.value}
                type="button"
                className={`rating-verdict${
                  verdict === option.value ? " is-selected" : ""
                }`}
                aria-pressed={verdict === option.value}
                onClick={() => setVerdict(option.value)}
              >
                {option.label}
              </button>
            ))}
          </div>

          {verdict ? (
            <div className="rating-detail">
              <div className="rating-tags">
                <span className="mono">Positive stamps · up to 2</span>
                <div className="rating-tag-list">
                  {STAMP_OPTIONS.map((option) => {
                    const selected = tags.includes(option.value);
                    return (
                      <button
                        key={option.value}
                        type="button"
                        className={`rating-tag${selected ? " is-selected" : ""}`}
                        aria-pressed={selected}
                        disabled={!selected && tags.length >= 2}
                        onClick={() => toggleTag(option.value)}
                      >
                        {option.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {rating.status === "error" && rating.message ? (
                <p className="rating-error" role="alert">
                  {rating.message}
                </p>
              ) : null}

              <div className="rating-actions">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={rating.status === "sending"}
                >
                  {rating.status === "sending" ? "Sending…" : "Send privately"}
                </button>
              </div>
            </div>
          ) : null}
        </form>
      ) : null}

      {rating.status === "sent" && !spark ? (
        <div className="rating-sent" role="status">
          <Check size={15} aria-hidden />
          <div>
            <strong>Note sent privately.</strong>
            <span>
              {rating.alreadyRated
                ? "That note was already on file."
                : "They will only know if they said yes too."}
            </span>
            {rating.tags.length > 0 ? (
              <span className="rating-sent-tags">
                {rating.tags.map((tag) => (
                  <span key={tag} className="rating-sent-tag">
                    {stampLabel(tag)}
                  </span>
                ))}
              </span>
            ) : null}
          </div>
        </div>
      ) : null}

      <div className="ended-links">
        <span>Endings are normal here.</span>
        <a href="/legal/safety" target="_blank" rel="noreferrer">
          Safety guide
        </a>
        <Link to="/legal/guidelines">House rules</Link>
      </div>
    </section>
  );
}
