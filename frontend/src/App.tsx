import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import FindParkingPanel from "./components/FindParkingPanel";
import MapView from "./components/MapView";
import ResultCard from "./components/ResultCard";
import RulesTable from "./components/RulesTable";
import SignUploadPanel from "./components/SignUploadPanel";
import TimelineScrubber from "./components/TimelineScrubber";
import type {
  CurbFeatureCollection,
  DemoScenario,
  FindParkingResponse,
  LegalityResponse,
  RuleOut,
  SignOut,
  TimelineResponse,
} from "./types";

function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

export default function App() {
  const [curbs, setCurbs] = useState<CurbFeatureCollection | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [at, setAt] = useState(() => toLocalInputValue(new Date()));
  const [hasPermit, setHasPermit] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [duration, setDuration] = useState<string>("");
  const [result, setResult] = useState<LegalityResponse | null>(null);
  const [rules, setRules] = useState<RuleOut[]>([]);
  const [signs, setSigns] = useState<SignOut[]>([]);
  const [scenarios, setScenarios] = useState<DemoScenario[]>([]);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [stepIndex, setStepIndex] = useState<number | null>(null);
  const [findResults, setFindResults] = useState<FindParkingResponse | null>(null);

  const refreshCurbs = useCallback((atValue?: string) => {
    api.curbs(atValue).then(setCurbs).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    refreshCurbs(at);
    api.scenarios().then(setScenarios).catch(() => {});
    api.timeline(24, 30).then(setTimeline).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Time-travel scrubbing: recolor the map from the preloaded timeline and
  // keep the datetime picker in sync with the scrubbed moment.
  const scrub = useCallback(
    (index: number) => {
      setStepIndex(index);
      if (timeline) setAt(timeline.steps[index].slice(0, 16));
    },
    [timeline],
  );

  const displayedCurbs = useMemo<CurbFeatureCollection | null>(() => {
    if (!curbs) return null;
    if (stepIndex == null || !timeline) return curbs;
    return {
      ...curbs,
      features: curbs.features.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          status: timeline.segments[f.id]?.[stepIndex] ?? f.properties.status,
        },
      })),
    };
  }, [curbs, timeline, stepIndex]);

  const dimmedIds = useMemo<Set<string> | null>(() => {
    if (!findResults || !curbs) return null;
    const legal = new Set(
      findResults.candidates.filter((c) => c.legal_for_window).map((c) => c.curb_segment_id),
    );
    return new Set(curbs.features.map((f) => f.id).filter((id) => !legal.has(id)));
  }, [findResults, curbs]);

  const refreshSegmentData = useCallback((segmentId: string) => {
    api.rules(segmentId).then(setRules).catch(() => setRules([]));
    api.signs(segmentId).then(setSigns).catch(() => setSigns([]));
  }, []);

  function selectSegment(id: string) {
    setSelectedId(id);
    setResult(null);
    setError(null);
    refreshSegmentData(id);
  }

  async function check(overrides?: {
    segmentId?: string;
    at?: string;
    hasPermit?: boolean;
    isLoading?: boolean;
    duration?: number | null;
  }) {
    const segmentId = overrides?.segmentId ?? selectedId;
    if (!segmentId) return;
    setChecking(true);
    setError(null);
    try {
      const response = await api.checkLegality({
        curb_segment_id: segmentId,
        at: overrides?.at ?? at,
        vehicle: {
          has_permit: overrides?.hasPermit ?? hasPermit,
          is_loading: overrides?.isLoading ?? isLoading,
          intended_duration_minutes:
            overrides?.duration !== undefined
              ? overrides.duration
              : duration
                ? Number(duration)
                : null,
        },
      });
      setResult(response);
      refreshCurbs(overrides?.at ?? at);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setChecking(false);
    }
  }

  function runScenario(scenario: DemoScenario) {
    const atValue = scenario.at.slice(0, 16);
    setStepIndex(null);
    setFindResults(null);
    setSelectedId(scenario.curb_segment_id);
    setAt(atValue);
    setHasPermit(scenario.has_permit);
    setIsLoading(scenario.is_loading);
    setDuration(scenario.intended_duration_minutes?.toString() ?? "");
    refreshSegmentData(scenario.curb_segment_id);
    void check({
      segmentId: scenario.curb_segment_id,
      at: atValue,
      hasPermit: scenario.has_permit,
      isLoading: scenario.is_loading,
      duration: scenario.intended_duration_minutes,
    });
  }

  const selectedProps = useMemo(
    () => curbs?.features.find((f) => f.id === selectedId)?.properties ?? null,
    [curbs, selectedId],
  );
  const activeRuleIds = useMemo(
    () => new Set(result?.active_rules.map((r) => r.rule_id) ?? []),
    [result],
  );

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>CurbRules AI</h1>
          <span className="subtitle">Block-level parking legality · Hayes Valley, SF</span>
        </div>
        <div className="scenario-picker">
          <label htmlFor="scenario">Demo scenario</label>
          <select
            id="scenario"
            defaultValue=""
            onChange={(e) => {
              const scenario = scenarios.find((s) => s.id === e.target.value);
              if (scenario) runScenario(scenario);
            }}
          >
            <option value="" disabled>
              Pick a scenario…
            </option>
            {scenarios.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </div>
      </header>

      <div className="main">
        <div className="map-wrap">
          <MapView
            curbs={displayedCurbs}
            selectedId={selectedId}
            dimmedIds={dimmedIds}
            onSelect={selectSegment}
          />
          <TimelineScrubber
            timeline={timeline}
            stepIndex={stepIndex}
            onScrub={scrub}
            onReset={() => {
              setStepIndex(null);
              refreshCurbs();
            }}
          />
        </div>

        <aside className="side-panel">
          <FindParkingPanel
            at={at}
            hasPermit={hasPermit}
            results={findResults}
            onResults={setFindResults}
            onPick={selectSegment}
          />
          {!selectedId ? (
            <div className="placeholder">
              <h2>Click a curb segment</h2>
              <p>
                Colored lines are curb segments, tinted by their legality <em>right now</em>.
                Click one to inspect its rules and check a specific date and time.
              </p>
              <div className="legend">
                {(["LEGAL", "ILLEGAL", "CAUTION", "UNKNOWN"] as const).map((s) => (
                  <span key={s} className={`legend-item legend-${s.toLowerCase()}`}>
                    {s}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <>
              <div className="segment-header">
                <h2>{selectedProps?.street_name}</h2>
                <p>{selectedProps?.block_label}</p>
              </div>

              <div className="controls">
                <label>
                  Date &amp; time
                  <input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} />
                </label>
                <div className="controls-row">
                  <label className="checkbox">
                    <input
                      type="checkbox"
                      checked={hasPermit}
                      onChange={(e) => setHasPermit(e.target.checked)}
                    />
                    Resident permit
                  </label>
                  <label className="checkbox">
                    <input
                      type="checkbox"
                      checked={isLoading}
                      onChange={(e) => setIsLoading(e.target.checked)}
                    />
                    Loading
                  </label>
                  <label className="duration">
                    Stay (min)
                    <input
                      type="number"
                      min={1}
                      placeholder="—"
                      value={duration}
                      onChange={(e) => setDuration(e.target.value)}
                    />
                  </label>
                </div>
                <button className="btn-primary" onClick={() => check()} disabled={checking}>
                  {checking ? "Checking…" : "Check legality"}
                </button>
              </div>

              {error && <p className="error">{error}</p>}
              {result && <ResultCard result={result} />}

              <RulesTable
                title="All rules on this curb"
                rows={rules.map((r) => ({
                  rule: r.rule,
                  highlight: activeRuleIds.has(r.id),
                  note: activeRuleIds.has(r.id) ? "active at selected time" : undefined,
                }))}
              />

              <SignUploadPanel
                segmentId={selectedId}
                signs={signs}
                onSignsChanged={() => refreshSegmentData(selectedId)}
              />
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
