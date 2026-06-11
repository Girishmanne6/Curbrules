# CurbRules AI

**A block-level parking legality engine for San Francisco's Hayes Valley.**
Click a curb segment on a map, pick a date/time, and get a deterministic
verdict — LEGAL / ILLEGAL / CAUTION / UNKNOWN — with a step-by-step explanation,
the active rules, and when the rules next change.

The AI layer (OpenAI vision) converts parking-sign photos into structured rule
objects. It **never** decides legality. Legality is computed exclusively by a
deterministic, fully unit-tested rule engine.

![status legend](https://img.shields.io/badge/LEGAL-2ecc71?style=flat-square) ![status legend](https://img.shields.io/badge/ILLEGAL-e74c3c?style=flat-square) ![status legend](https://img.shields.io/badge/CAUTION-f5a623?style=flat-square) ![status legend](https://img.shields.io/badge/UNKNOWN-8e9aab?style=flat-square)

## Screenshots

| Map + time-travel scrubber | Street-cleaning verdict + rules | Find legal parking |
|---|---|---|
| ![Map overview](docs/screenshots/01-map-overview.png) | ![Legality verdict](docs/screenshots/02-legality-verdict.png) | ![Find parking](docs/screenshots/03-find-parking.png) |

---

## Quick start

```bash
cp .env.example .env        # paste your OPENAI_API_KEY (optional — mock works without it)
docker compose up --build
```

Then open **http://localhost:5173**. The database is created and seeded
automatically on first boot (28 curb segments — one per block face — with 57
signs and 57 rules across 14 street blocks on 6 Hayes Valley streets).

- Frontend: http://localhost:5173
- API + OpenAPI docs: http://localhost:8000/docs

### Local dev without Docker (SQLite fallback)

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\activate   # (or source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload                     # uses SQLite + inline background tasks

# frontend
cd frontend
npm install && npm run dev
```

### Run the tests

```bash
cd backend
python -m pytest tests -v        # 71 tests, no network or database server needed
```

### Regenerate README screenshots

With backend and frontend running locally:

```bash
npm install playwright          # one-time, repo root
npx playwright install chromium # one-time
node scripts/capture-screenshots.mjs
```

---

## Architecture

```mermaid
flowchart LR
    subgraph Frontend["React + Vite + MapLibre GL"]
        UI[Map + side panel<br/>scenario picker, sign upload]
    end

    subgraph Backend["FastAPI"]
        API[REST API]
        ENGINE["Legality Engine<br/>(deterministic, pure functions)"]
        DSL["Rule DSL<br/>(Pydantic schema)"]
        EXTIF["SignRuleExtractor<br/>(interface)"]
    end

    subgraph Workers["RQ worker (or inline background task)"]
        JOB[Sign extraction job]
    end

    OPENAI["OpenAI vision model"]
    MOCK["Mock extractor<br/>(tests / offline)"]
    DB[("PostgreSQL + PostGIS")]
    REDIS[("Redis")]

    UI -->|GeoJSON, legality checks| API
    API --> ENGINE
    ENGINE --> DSL
    API -->|enqueue| REDIS --> JOB
    JOB --> EXTIF
    EXTIF -.-> OPENAI
    EXTIF -.-> MOCK
    JOB -->|validated rules only| DB
    API --> DB
```

**The AI boundary (the most important design decision).**
The extractor's contract is: *sign photo in → validated rule-DSL JSON out*.
Its output is strictly validated by Pydantic before anything is persisted;
malformed output marks the sign `NEEDS_REVIEW` instead of polluting the rule
store. The legality verdict is computed only by `services/legality_engine.py`
— a pure function of `(rules, datetime, vehicle context)` with no model call
in the path. This means verdicts are reproducible, auditable, testable, and
the AI can be swapped (or fail) without affecting decision correctness.

### Repository layout

```
backend/
  app/
    schemas/rules.py        # the rule DSL (single source of truth)
    services/temporal.py    # day/time/overnight/holiday window math (pure)
    services/legality_engine.py  # priority resolution + verdict (pure)
    services/extraction/    # SignRuleExtractor interface, OpenAI + mock impls
    services/tasks.py       # RQ / background-task dispatch
    api/                    # FastAPI routers
    seed/                   # Hayes Valley seed data + generated sign SVGs
  tests/                    # 60 unit + integration tests
frontend/
  src/components/           # MapView, ResultCard, RulesTable, SignUploadPanel
docker-compose.yml          # db (PostGIS), redis, backend, worker, frontend
```

---

## Database schema

```mermaid
erDiagram
    CURB_SEGMENTS ||--o{ PARKING_SIGNS : has
    CURB_SEGMENTS ||--o{ PARKING_RULES : has
    PARKING_SIGNS ||--o{ PARKING_RULES : produced

    CURB_SEGMENTS {
        string id PK "deterministic, e.g. seg-hayes-st-gough-st-octavia-blvd-n"
        string street_name
        string side_of_street "N/S/E/W"
        string neighborhood
        geometry geom "PostGIS LINESTRING, SRID 4326"
        json geom_geojson "mirrored for serving"
        json meta
    }
    PARKING_SIGNS {
        string id PK
        string curb_segment_id FK
        string image_url
        text raw_text "verbatim sign text"
        json extracted_rules_json
        float confidence
        string status "PENDING|EXTRACTING|EXTRACTED|NEEDS_REVIEW|FAILED"
        datetime created_at
    }
    PARKING_RULES {
        string id PK
        string curb_segment_id FK
        string sign_id FK "nullable"
        string rule_type
        int priority
        json payload "full rule DSL object"
    }
```

`parking_rules.payload` holds the normalized rule DSL — the only thing the
engine reads. Signs keep their raw extraction for auditability.

## The rule DSL

```json
{
  "type": "STREET_CLEANING",
  "days": ["TUE"],
  "start_time": "10:00",
  "end_time": "12:00",
  "effective_start_date": null,
  "effective_end_date": null,
  "exceptions": ["CITY_HOLIDAY"],
  "max_duration_minutes": null,
  "permit_zone": null,
  "priority": 100,
  "source": "SIGN_PHOTO",
  "confidence": 0.91
}
```

Supported types: `NO_PARKING`, `STREET_CLEANING`, `METERED`, `PERMIT_ONLY`,
`LOADING_ZONE`, `MAX_DURATION`, `FREE_PARKING`.

Semantics worth noting:

- `days: null` = every day; `start_time/end_time: null` = all day.
- `start_time > end_time` = **overnight window** that wraps midnight
  (`22:00–06:00` anchored to the matched day).
- `exceptions: ["CITY_HOLIDAY"]` suspends the rule on city holidays
  (placeholder calendar behind an injectable `HolidayProvider`).

### Conflict resolution (priority)

| Priority | Rule | Verdict when active |
|---|---|---|
| 100 | `NO_PARKING`, `STREET_CLEANING` | ILLEGAL — overrides everything |
| 80 | `LOADING_ZONE` | ILLEGAL, unless the user selects "loading" |
| 60 | `PERMIT_ONLY` | LEGAL with permit; CAUTION (visitor limit) or ILLEGAL without |
| 50 | `MAX_DURATION` | LEGAL; ILLEGAL if intended stay exceeds the limit |
| 40 | `METERED` | LEGAL + "pay meter" flag |
| 10 | `FREE_PARKING` | LEGAL |
| — | no rules at all | UNKNOWN |

Additional engine behavior:

- **Duration look-ahead** — legal now but your intended stay crosses into a
  prohibitive window → CAUTION with the exact crossing time.
- **Low-confidence downgrade** — a LEGAL verdict backed only by rules with
  confidence < 0.6 is downgraded to CAUTION.
- **Next rule change** — earliest upcoming window start/end across all rules
  (14-day horizon), so the UI can say "street cleaning starts at 10:00 AM".

---

## API

Interactive docs at `http://localhost:8000/docs`.

| Endpoint | Description |
|---|---|
| `GET /health` | Liveness + which DB/AI provider is active |
| `GET /curbs?bbox=&at=` | Curb segments as GeoJSON, status-colored at time `at` |
| `GET /curbs/{id}` | One segment + rule count |
| `GET /curbs/{id}/rules` | Normalized rules for a segment |
| `GET /curbs/{id}/signs` | Sign photos + extraction status |
| `POST /curbs/{id}/signs/upload` | Upload sign photo; async AI extraction |
| `POST /signs/{id}/approve` | Human review gate: commit extracted rules to the engine |
| `POST /signs/{id}/reject` | Discard an extraction; engine untouched |
| `POST /ai/extract-sign-rules` | Stateless: photo in → rule DSL out (no persistence) |
| `POST /legality/check` | Deterministic legality verdict |
| `GET /legality/timeline` | Bulk statuses for all segments across a time range (map time-travel) |
| `POST /legality/find` | Rank curbs that stay legal for an intended parking window |
| `GET /demo/scenarios` | 10 self-verifying demo scenarios |

### Example: legality check

```bash
curl -X POST http://localhost:8000/legality/check \
  -H "Content-Type: application/json" \
  -d '{
    "curb_segment_id": "seg-hayes-st-franklin-st-gough-st-n",
    "at": "2026-06-16T10:35:00",
    "vehicle": {"has_permit": false, "intended_duration_minutes": 60}
  }'
```

```json
{
  "status": "ILLEGAL",
  "reason": "Street cleaning restriction is active (TUE 10:00 AM-12:00 PM).",
  "active_rules": [
    {"rule": {"type": "STREET_CLEANING", "...": "..."}, "verdict_contribution": "drove verdict"},
    {"rule": {"type": "METERED", "...": "..."}, "verdict_contribution": "overridden by higher priority"}
  ],
  "next_rule_change": {"at": "2026-06-16T12:00:00-07:00", "description": "Street Cleaning (TUE 10:00 AM-12:00 PM) ends."},
  "explanation_steps": [
    "Selected curb segment has 2 rule(s).",
    "Evaluation time is Tuesday 10:35 AM (2026-06-16).",
    "METERED rule matches now (MON/TUE/WED/THU/FRI/SAT 9:00 AM-6:00 PM).",
    "STREET_CLEANING rule matches now (TUE 10:00 AM-12:00 PM).",
    "STREET_CLEANING (priority 100) overrides lower-priority rules: METERED.",
    "Next rule change: Street Cleaning (TUE 10:00 AM-12:00 PM) ends. at Tuesday 12:00 PM."
  ],
  "confidence": 0.95,
  "requires_payment": false,
  "source_sign_ids": ["sign-..."]
}
```

### Example: AI extraction (stateless)

```bash
curl -X POST http://localhost:8000/ai/extract-sign-rules \
  -F "file=@sign_photo.jpg" -F "hint=street cleaning"
```

Returns `{"raw_text": "...", "rules": [...rule DSL...], "confidence": 0.93}` —
note: structured rules, **not** a legality verdict.

---

## Demo scenarios

`GET /demo/scenarios` returns 10 scenarios with times computed relative to
"now" (e.g. *next Tuesday 10:35 AM*) so they always demo live. The test suite
asserts every scenario evaluates to its expected status:

1. Legal now, street cleaning later
2. Illegal now — street cleaning in progress
3. Metered parking, currently legal
4. Permit-only block without a permit (tow-away)
5. Permit-only block with a permit
6. Loading zone during loading hours
7. No rules known → UNKNOWN
8. Intended stay crosses into street cleaning → CAUTION
9. Overnight tow-away window active
10. Visitor parking in a permit zone (2-hour cap) → CAUTION

## Interactive features

- **Time-travel scrubber** — drag the timeline at the bottom of the map (or
  hit ▶) and watch all 28 curb segments recolor as street-cleaning windows
  sweep through the neighborhood. Powered by one bulk `/legality/timeline`
  call using the engine's status-only fast path.
- **Live countdown** — every verdict shows a ticking countdown to the next
  rule change ("street cleaning starts in 2h 25m") with a progress bar.
- **Find legal parking** — enter how long you need; the map dims every curb
  that won't stay legal for your whole window and ranks the rest by how much
  breathing room they have before the next restriction.
- **Human-in-the-loop AI review** — extracted rules are held on the sign
  until you review the structured output side-by-side with the photo and
  click Approve. Nothing reaches the legality engine without a human gate;
  Reject discards the extraction entirely.

## Test coverage

`backend/tests` — 71 tests, all runnable offline in ~1.5 seconds:

- **Temporal** — day/time matching, half-open window boundaries, overnight
  wraps (incl. day-anchored overnight), effective date ranges, holiday
  exceptions, next-transition math.
- **Engine** — every priority conflict, permit logic (strict, visitor-limit,
  zone mismatch), duration look-ahead, meter limits, low-confidence
  downgrades, explanation steps, UNKNOWN handling.
- **Extraction** — mock extractor templates and strict rejection of malformed
  AI output (unknown rule types, half-specified windows, bad confidence).
- **Bulk paths** — `quick_status` is asserted to never diverge from the full
  `evaluate`, plus minutes-until-restriction math for the parking finder.
- **API** — seeded GeoJSON, bbox filtering, legality endpoint, timeline
  transitions, find-parking ranking, the full upload→extract→review→approve
  pipeline (including reject), and all demo scenarios.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `OPENAI_API_KEY` | — | from `.env`, never hardcoded; without it the mock extractor runs |
| `AI_PROVIDER` | `auto` | `openai` \| `mock` \| `auto` |
| `DATABASE_URL` | SQLite file | compose sets Postgres+PostGIS |
| `REDIS_URL` | — | set → extraction runs on the RQ worker; unset → inline background task |
| `LOCAL_TIMEZONE` | `America/Los_Angeles` | naive datetimes are interpreted in this zone |

## Scaling from 10 blocks to citywide

The MVP is deliberately small, but nothing in the design is demo-only:

1. **Ingestion** — curb segments and sweeping schedules exist in SF open data
   (SFMTA curb regulations, street sweeping GIS). A batch ingest job writing
   into the same `curb_segments` / `parking_rules` tables replaces the seed
   module; the engine and API are unchanged.
2. **Spatial queries** — `GET /curbs?bbox=` already uses PostGIS
   (`ST_Intersects` + GiST index) on Postgres; citywide is the same query over
   more rows, plus vector tiles (`ST_AsMVT`) once payloads get large.
3. **Rule volume** — rules are per-segment rows; legality checks load one
   segment's rules (tens, not millions). Hot segments cache trivially
   (Redis, keyed by segment + rules version).
4. **Extraction throughput** — extraction is already an asynchronous queue
   job; scale by adding RQ workers. A human-review queue for
   `NEEDS_REVIEW` / low-confidence signs is the natural next service.
5. **Map coloring** — the demo colors all segments per request; citywide this
   becomes a periodically materialized "current status" layer or a
   client-side evaluation of cached rules.
6. **Correctness** — because the engine is a pure function over the DSL,
   expanding coverage never changes decision logic — only data volume.

## Non-goals

No payments, no citywide ingestion, no enforcement tracking, no ticket
prediction, no chatbot — and the AI never answers "is parking legal".

## Resume bullets (feel free to adapt)

- Built a parking-legality engine (FastAPI, PostgreSQL/PostGIS, React +
  MapLibre) that renders block-level curb rules on a map and returns
  deterministic LEGAL/ILLEGAL/CAUTION verdicts with step-by-step explanations.
- Designed a normalized parking-rule DSL and a pure-function rule engine
  handling day/time windows, overnight wraps, holiday exceptions, priority
  conflicts, and duration look-ahead — covered by 60 unit/integration tests.
- Integrated an OpenAI vision pipeline behind a mockable extractor interface
  that converts sign photos into schema-validated rules asynchronously (RQ),
  keeping AI strictly out of the legality decision path.
