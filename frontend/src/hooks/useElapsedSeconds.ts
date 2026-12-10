import { useEffect, useState } from "react";

export function useElapsedSeconds(
  start: string | null | undefined,
  tickMs = 1000,
) {
  const [seconds, setSeconds] = useState(() => {
    if (!start) return 0;
    return Math.max(0, Math.floor((Date.now() - new Date(start).getTime()) / 1000));
  });

  useEffect(() => {
    if (!start) {
      setSeconds(0);
      return;
    }
    const update = () => {
      setSeconds(
        Math.max(0, Math.floor((Date.now() - new Date(start).getTime()) / 1000)),
      );
    };
    update();
    const timer = window.setInterval(update, tickMs);
    return () => window.clearInterval(timer);
  }, [start, tickMs]);

  return seconds;
}
