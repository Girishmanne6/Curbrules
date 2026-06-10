import type { LegalityResponse } from "../types";
import { STATUS_COLORS } from "../types";
import Countdown from "./Countdown";

const STATUS_LABEL: Record<string, string> = {
  LEGAL: "Legal to park",
  ILLEGAL: "Do not park",
  CAUTION: "Park with caution",
  UNKNOWN: "Unknown",
};

export default function ResultCard({ result }: { result: LegalityResponse }) {
  const color = STATUS_COLORS[result.status];
  return (
    <div className="result-card" style={{ borderColor: color }}>
      <div className="result-status" style={{ background: color }}>
        {STATUS_LABEL[result.status] ?? result.status}
      </div>
      <p className="result-reason">{result.reason}</p>

      <div className="result-badges">
        {result.requires_payment && <span className="badge badge-pay">Pay meter</span>}
        {result.max_duration_minutes != null && (
          <span className="badge">Limit {result.max_duration_minutes} min</span>
        )}
        <span className="badge badge-conf">
          Confidence {(result.confidence * 100).toFixed(0)}%
        </span>
      </div>

      {result.next_rule_change && (
        <div className="next-change">
          <span className="next-change-label">Next rule change</span>
          <strong>
            {new Date(result.next_rule_change.at).toLocaleString([], {
              weekday: "short",
              month: "short",
              day: "numeric",
              hour: "numeric",
              minute: "2-digit",
            })}
          </strong>
          <span className="next-change-desc">{result.next_rule_change.description}</span>
          <Countdown target={result.next_rule_change.at} evaluatedAt={result.evaluated_at} />
        </div>
      )}

      <details className="explanation" open>
        <summary>How the engine decided ({result.explanation_steps.length} steps)</summary>
        <ol>
          {result.explanation_steps.map((step, i) => (
            <li key={i}>{step}</li>
          ))}
        </ol>
      </details>
    </div>
  );
}
