import type {
  CurbFeatureCollection,
  DemoScenario,
  FindParkingResponse,
  LegalityResponse,
  RuleOut,
  SignOut,
  TimelineResponse,
} from "./types";

export const API_URL =
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `${response.status} ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  curbs: (at?: string) =>
    request<CurbFeatureCollection>(`/curbs${at ? `?at=${encodeURIComponent(at)}` : ""}`),

  rules: (segmentId: string) => request<RuleOut[]>(`/curbs/${segmentId}/rules`),

  signs: (segmentId: string) => request<SignOut[]>(`/curbs/${segmentId}/signs`),

  sign: (signId: string) => request<SignOut>(`/signs/${signId}`),

  scenarios: () => request<DemoScenario[]>(`/demo/scenarios`),

  checkLegality: (body: {
    curb_segment_id: string;
    at: string;
    vehicle: {
      has_permit: boolean;
      is_loading: boolean;
      intended_duration_minutes: number | null;
    };
  }) =>
    request<LegalityResponse>(`/legality/check`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  timeline: (hours = 24, stepMinutes = 30) =>
    request<TimelineResponse>(`/legality/timeline?hours=${hours}&step_minutes=${stepMinutes}`),

  findParking: (body: {
    at: string;
    duration_minutes: number;
    vehicle: { has_permit: boolean; is_loading: boolean };
  }) =>
    request<FindParkingResponse>(`/legality/find`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  approveSign: (signId: string) =>
    request<SignOut>(`/signs/${signId}/approve`, { method: "POST" }),

  rejectSign: (signId: string) =>
    request<SignOut>(`/signs/${signId}/reject`, { method: "POST" }),

  uploadSign: (segmentId: string, file: File, hint?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (hint) form.append("hint", hint);
    return request<SignOut>(`/curbs/${segmentId}/signs/upload`, {
      method: "POST",
      body: form,
    });
  },
};
