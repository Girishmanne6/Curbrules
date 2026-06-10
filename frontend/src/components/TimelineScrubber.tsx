import { useEffect, useRef, useState } from "react";
import type { TimelineResponse } from "../types";

interface Props {
  timeline: TimelineResponse | null;
  stepIndex: number | null;
  onScrub: (index: number) => void;
  onReset: () => void;
}

export default function TimelineScrubber({ timeline, stepIndex, onScrub, onReset }: Props) {
  const [playing, setPlaying] = useState(false);
  const playRef = useRef<number | null>(null);
  const indexRef = useRef(stepIndex);
  indexRef.current = stepIndex;

  useEffect(() => {
    if (!playing || !timeline) return;
    playRef.current = window.setInterval(() => {
      const next = ((indexRef.current ?? -1) + 1) % timeline.steps.length;
      onScrub(next);
    }, 280);
    return () => {
      if (playRef.current) window.clearInterval(playRef.current);
    };
  }, [playing, timeline, onScrub]);

  if (!timeline) return null;

  const label =
    stepIndex == null
      ? "Live (now)"
      : new Date(timeline.steps[stepIndex]).toLocaleString([], {
          weekday: "short",
          hour: "numeric",
          minute: "2-digit",
        });

  return (
    <div className="scrubber">
      <button
        className="scrubber-play"
        title={playing ? "Pause" : "Play through 24 hours"}
        onClick={() => setPlaying((p) => !p)}
      >
        {playing ? "❚❚" : "▶"}
      </button>
      <input
        type="range"
        min={0}
        max={timeline.steps.length - 1}
        value={stepIndex ?? 0}
        onChange={(e) => {
          setPlaying(false);
          onScrub(Number(e.target.value));
        }}
      />
      <span className={`scrubber-label${stepIndex == null ? " scrubber-live" : ""}`}>{label}</span>
      {stepIndex != null && (
        <button
          className="scrubber-reset"
          onClick={() => {
            setPlaying(false);
            onReset();
          }}
        >
          Live
        </button>
      )}
    </div>
  );
}
