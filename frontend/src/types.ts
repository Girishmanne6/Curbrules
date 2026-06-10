export type LegalityStatus = "LEGAL" | "ILLEGAL" | "CAUTION" | "UNKNOWN";

export interface RuleDSL {
  type: string;
  days: string[] | null;
  start_time: string | null;
  end_time: string | null;
  exceptions: string[];
  max_duration_minutes: number | null;
  permit_zone: string | null;
  priority: number;
  source: string;
  confidence: number;
  notes?: string | null;
}

export interface ActiveRule {
  rule: RuleDSL;
  rule_id: string | null;
  sign_id: string | null;
  verdict_contribution: string;
}

export interface LegalityResponse {
  status: LegalityStatus;
  reason: string;
  active_rules: ActiveRule[];
  next_rule_change: { at: string; description: string } | null;
  explanation_steps: string[];
  confidence: number;
  requires_payment: boolean;
  max_duration_minutes: number | null;
  source_sign_ids: string[];
  evaluated_at: string;
  curb_segment_id: string;
}

export interface CurbProperties {
  id: string;
  street_name: string;
  side_of_street: string;
  neighborhood: string;
  block_label: string;
  status: LegalityStatus;
  reason: string;
}

export interface RuleOut {
  id: string;
  curb_segment_id: string;
  sign_id: string | null;
  rule: RuleDSL;
}

export interface SignOut {
  id: string;
  curb_segment_id: string;
  image_url: string;
  raw_text: string | null;
  extracted_rules_json: RuleDSL[] | null;
  confidence: number | null;
  status: string;
  error: string | null;
  created_at: string;
}

export interface DemoScenario {
  id: string;
  title: string;
  description: string;
  curb_segment_id: string;
  at: string;
  has_permit: boolean;
  is_loading: boolean;
  intended_duration_minutes: number | null;
  expected_status: LegalityStatus;
}

export interface TimelineResponse {
  steps: string[];
  step_minutes: number;
  segments: Record<string, LegalityStatus[]>;
}

export interface FindCandidate {
  curb_segment_id: string;
  street_name: string;
  block_label: string | null;
  legal_for_window: boolean;
  status_now: LegalityStatus;
  minutes_until_restriction: number | null;
  reason: string;
}

export interface FindParkingResponse {
  at: string;
  duration_minutes: number;
  candidates: FindCandidate[];
}

export interface CurbFeature {
  type: "Feature";
  id: string;
  geometry: { type: "LineString"; coordinates: [number, number][] };
  properties: CurbProperties;
}

export interface CurbFeatureCollection {
  type: "FeatureCollection";
  features: CurbFeature[];
}

export const STATUS_COLORS: Record<LegalityStatus, string> = {
  LEGAL: "#2ecc71",
  ILLEGAL: "#e74c3c",
  CAUTION: "#f5a623",
  UNKNOWN: "#8e9aab",
};
