import { useRef, useState } from "react";
import { API_URL, api } from "../api";
import type { SignOut } from "../types";

interface Props {
  segmentId: string;
  signs: SignOut[];
  onSignsChanged: () => void;
}

export default function SignUploadPanel({ segmentId, signs, onSignsChanged }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [hint, setHint] = useState("");
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState<SignOut | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function upload() {
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setBusy(true);
    setMessage(null);
    setReview(null);
    try {
      const sign = await api.uploadSign(segmentId, file, hint || undefined);
      let latest = sign;
      for (let i = 0; i < 20 && ["PENDING", "EXTRACTING"].includes(latest.status); i++) {
        await new Promise((r) => setTimeout(r, 1000));
        latest = await api.sign(sign.id);
      }
      if (latest.status === "EXTRACTED") {
        setReview(latest); // human-in-the-loop: show extraction for approval
      } else {
        setMessage(`Extraction status: ${latest.status}${latest.error ? ` — ${latest.error}` : ""}`);
      }
      if (fileRef.current) fileRef.current.value = "";
      onSignsChanged();
    } catch (err) {
      setMessage(`Upload failed: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approve: boolean) {
    if (!review) return;
    setBusy(true);
    try {
      const updated = approve ? await api.approveSign(review.id) : await api.rejectSign(review.id);
      setMessage(
        approve
          ? `Approved — ${updated.extracted_rules_json?.length ?? 0} rule(s) are now live in the legality engine.`
          : "Rejected — extraction discarded, engine unchanged.",
      );
      setReview(null);
      onSignsChanged();
    } catch (err) {
      setMessage((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="upload-panel">
      <h3>Sign photos ({signs.length})</h3>
      {signs.length > 0 && (
        <div className="sign-gallery">
          {signs.map((sign) => (
            <a
              key={sign.id}
              href={`${API_URL}${sign.image_url}`}
              target="_blank"
              rel="noreferrer"
              title={sign.raw_text ?? sign.status}
            >
              <img src={`${API_URL}${sign.image_url}`} alt={sign.raw_text ?? "parking sign"} />
              <span className={`sign-status sign-${sign.status.toLowerCase()}`}>{sign.status}</span>
            </a>
          ))}
        </div>
      )}

      {review ? (
        <div className="review-card">
          <h4>Review extraction</h4>
          <p className="review-raw">
            “{review.raw_text}”
            <span className="badge badge-conf">
              {((review.confidence ?? 0) * 100).toFixed(0)}% confident
            </span>
          </p>
          <div className="review-rules">
            {(review.extracted_rules_json ?? []).map((rule, i) => (
              <div key={i} className="review-rule">
                <span className={`rule-chip rule-${rule.type.toLowerCase()}`}>
                  {rule.type.replace(/_/g, " ")}
                </span>
                <code>
                  {rule.days?.join("/") ?? "every day"}
                  {rule.start_time ? ` ${rule.start_time}–${rule.end_time}` : " all day"}
                  {rule.permit_zone ? ` · zone ${rule.permit_zone}` : ""}
                  {rule.max_duration_minutes ? ` · max ${rule.max_duration_minutes}m` : ""}
                </code>
              </div>
            ))}
          </div>
          <p className="review-note">
            Nothing reaches the legality engine until you approve. This is the human gate on AI
            output.
          </p>
          <div className="review-actions">
            <button className="btn-approve" onClick={() => decide(true)} disabled={busy}>
              Approve → commit rules
            </button>
            <button className="btn-reject" onClick={() => decide(false)} disabled={busy}>
              Reject
            </button>
          </div>
        </div>
      ) : (
        <div className="upload-controls">
          <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" />
          <input
            type="text"
            placeholder='Optional hint, e.g. "street cleaning"'
            value={hint}
            onChange={(e) => setHint(e.target.value)}
          />
          <button onClick={upload} disabled={busy} className="btn-secondary">
            {busy ? "Extracting…" : "Upload & extract rules"}
          </button>
        </div>
      )}

      {message && <p className="upload-message">{message}</p>}
      <p className="upload-note">
        AI converts the photo into structured rules; you review and approve them. The legality
        verdict is always computed by the deterministic engine, never by the model.
      </p>
    </div>
  );
}
