import { useEffect, useState } from "react";

/**
 * A quiet countdown for a server-owned deadline. The client only formats the
 * remaining time; it never decides that a turn expired.
 */
export function GameClock({
  deadline,
  urgentBelow = 20,
}: {
  deadline: string | null;
  urgentBelow?: number;
}) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    setNow(Date.now());
    if (!deadline) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);

  if (!deadline) return null;
  const left = Math.max(0, Math.ceil((new Date(deadline).getTime() - now) / 1000));
  const minutes = Math.floor(left / 60);
  const seconds = String(left % 60).padStart(2, "0");
  return (
    <span
      className={`game-clock mono${left <= urgentBelow ? " is-urgent" : ""}`}
      aria-label={`${minutes} minutes ${seconds} seconds left`}
    >
      {minutes}:{seconds}
    </span>
  );
}
