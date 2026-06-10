import { useState } from "react";
import { api } from "../api";
import type { FindParkingResponse } from "../types";

interface Props {
  at: string;
  hasPermit: boolean;
  results: FindParkingResponse | null;
  onResults: (results: FindParkingResponse | null) => void;
  onPick: (segmentId: string) => void;
}

function formatLead(minutes: number | null): string {
  if (minutes == null) return "no upcoming restriction";
  if (minutes >= 60 * 24) return `${Math.floor(minutes / (60 * 24))}d+ until restriction`;
  if (minutes >= 60) return `${Math.floor(minutes / 60)}h ${Math.round(minutes % 60)}m until restriction`;
  return `${Math.round(minutes)}m until restriction`;
}

export default function FindParkingPanel({ at, hasPermit, results, onResults, onPick }: Props) {
  const [duration, setDuration] = useState("120");
  const [busy, setBusy] = useState(false);

  async function search() {
    setBusy(true);
    try {
      const response = await api.findParking({
        at,
        duration_minutes: Number(duration) || 120,
        vehicle: { has_permit: hasPermit, is_loading: false },
      });
      onResults(response);
    } finally {
      setBusy(false);
    }
  }

  const good = results?.candidates.filter((c) => c.legal_for_window) ?? [];

  return (
    <details className="find-panel" open={results != null}>
      <summary>Find legal parking</summary>
      <div className="find-controls">
        <label>
          I need
          <input
            type="number"
            min={5}
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
          />
          min starting at the selected time
        </label>
        <div className="find-buttons">
          <button className="btn-primary" onClick={search} disabled={busy}>
            {busy ? "Searching…" : "Search"}
          </button>
          {results && (
            <button className="btn-secondary" onClick={() => onResults(null)}>
              Clear
            </button>
          )}
        </div>
      </div>
      {results && (
        <div className="find-results">
          <p className="find-summary">
            {good.length} of {results.candidates.length} curbs stay legal for the full{" "}
            {results.duration_minutes} min. Others are dimmed on the map.
          </p>
          <ul>
            {good.slice(0, 8).map((c, i) => (
              <li key={c.curb_segment_id}>
                <button className="find-pick" onClick={() => onPick(c.curb_segment_id)}>
                  <span className="find-rank">#{i + 1}</span>
                  <span className="find-name">
                    {c.street_name}
                    <small>{c.block_label?.replace(`${c.street_name} `, "")}</small>
                  </span>
                  <span className="find-lead">{formatLead(c.minutes_until_restriction)}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </details>
  );
}
