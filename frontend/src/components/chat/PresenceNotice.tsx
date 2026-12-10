import { WifiOff } from "lucide-react";
import { useEffect, useState } from "react";

export function PresenceNotice({
  online,
  graceSeconds,
  partnerName,
}: {
  online: boolean;
  graceSeconds?: number;
  partnerName: string;
}) {
  const [remaining, setRemaining] = useState(graceSeconds ?? 25);

  useEffect(() => {
    if (online) return;
    setRemaining(graceSeconds ?? 25);
    const timer = window.setInterval(() => {
      setRemaining((current) => Math.max(0, current - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [online, graceSeconds]);

  if (online) return null;

  return (
    <div className="presence-notice" role="status">
      <WifiOff size={15} aria-hidden />
      <span>
        {remaining > 0 ? (
          <>
            <strong>{partnerName}'s connection dropped.</strong> They have{" "}
            {remaining}s to come back before this chat closes.
          </>
        ) : (
          <>
            <strong>Still waiting for {partnerName}.</strong> The server will
            close this chat if they do not return.
          </>
        )}
      </span>
    </div>
  );
}
