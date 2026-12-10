import {
  Ban,
  CloudOff,
  DoorOpen,
  HandHeart,
  ServerCrash,
  ShieldCheck,
  Sparkles,
  TimerOff,
  Users,
} from "lucide-react";
import { Link } from "react-router-dom";
import { endedCopy } from "../../lib/chatCopy";
import type { EndedState } from "../../lib/types";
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
  onFindAgain,
  onHome,
}: {
  ended: EndedState;
  onFindAgain: () => void;
  onHome: () => void;
}) {
  const copy = endedCopy(ended);
  const Icon = END_ICONS[ended.reason] ?? DoorOpen;
  const reported = ended.reason === "reported";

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

      {reported ? (
        <div className="ended-receipt">
          <ShieldCheck size={15} aria-hidden />
          Report received privately. A human can review it.
        </div>
      ) : null}

      <div className="ended-actions">
        <button type="button" className="btn btn-primary" onClick={onFindAgain}>
          <Users size={16} aria-hidden />
          Meet someone new
          <Sparkles size={14} aria-hidden />
        </button>
        <button type="button" className="btn btn-ghost" onClick={onHome}>
          Done for now
        </button>
      </div>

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
