import type { RuleDSL } from "../types";

function formatWindow(rule: RuleDSL): string {
  const days = rule.days?.length ? rule.days.join("/") : "Every day";
  if (!rule.start_time) return `${days}, all day`;
  const fmt = (t: string) => {
    const [h, m] = t.split(":").map(Number);
    const ampm = h >= 12 ? "PM" : "AM";
    return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${ampm}`;
  };
  return `${days} ${fmt(rule.start_time)}–${fmt(rule.end_time!)}`;
}

interface Row {
  rule: RuleDSL;
  highlight?: boolean;
  note?: string;
}

export default function RulesTable({ rows, title }: { rows: Row[]; title: string }) {
  if (rows.length === 0) {
    return (
      <div className="rules-table-empty">
        <h3>{title}</h3>
        <p>No rules recorded for this curb yet. Upload a sign photo below.</p>
      </div>
    );
  }
  return (
    <div className="rules-table-wrap">
      <h3>{title}</h3>
      <table className="rules-table">
        <thead>
          <tr>
            <th>Rule</th>
            <th>When</th>
            <th>Details</th>
            <th>Pri</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ rule, highlight, note }, i) => (
            <tr key={i} className={highlight ? "rule-active" : undefined}>
              <td>
                <span className={`rule-chip rule-${rule.type.toLowerCase()}`}>
                  {rule.type.replace(/_/g, " ")}
                </span>
                {note && <div className="rule-note">{note}</div>}
              </td>
              <td>{formatWindow(rule)}</td>
              <td>
                {[
                  rule.permit_zone && `Zone ${rule.permit_zone}`,
                  rule.max_duration_minutes && `${rule.max_duration_minutes} min max`,
                  rule.exceptions.includes("CITY_HOLIDAY") && "Except holidays",
                ]
                  .filter(Boolean)
                  .join(" · ") || "—"}
              </td>
              <td>{rule.priority}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
