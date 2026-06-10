import { useEffect, useState } from "react";

function formatRemaining(ms: number): string {
  const totalMinutes = Math.floor(ms / 60000);
  const h = Math.floor(totalMinutes / 60);
  const m = totalMinutes % 60;
  const s = Math.floor((ms % 60000) / 1000);
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

interface Props {
  target: string; // ISO datetime of the next rule change
  evaluatedAt: string; // ISO datetime the verdict was computed for
}

/**
 * Live ticking countdown when the verdict is for "now"; otherwise a static
 * offset relative to the selected evaluation time.
 */
export default function Countdown({ target, evaluatedAt }: Props) {
  const [, tick] = useState(0);
  const isLive = Math.abs(new Date(evaluatedAt).getTime() - Date.now()) < 2 * 60 * 1000;

  useEffect(() => {
    if (!isLive) return;
    const id = window.setInterval(() => tick((n) => n + 1), 1000);
    return () => window.clearInterval(id);
  }, [isLive, target]);

  const base = isLive ? Date.now() : new Date(evaluatedAt).getTime();
  const remaining = new Date(target).getTime() - base;
  if (remaining <= 0) return null;

  // Progress bar fills as the change approaches (within a 12h lookahead window)
  const windowMs = 12 * 60 * 60 * 1000;
  const progress = Math.min(1, Math.max(0, 1 - remaining / windowMs));

  return (
    <div className="countdown">
      <div className="countdown-text">
        <span className="countdown-value">{formatRemaining(remaining)}</span>
        <span className="countdown-suffix">{isLive ? "from now" : "after selected time"}</span>
      </div>
      <div className="countdown-bar">
        <div className="countdown-fill" style={{ width: `${progress * 100}%` }} />
      </div>
    </div>
  );
}
