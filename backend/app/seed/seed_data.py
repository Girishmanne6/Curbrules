"""Seed data: a realistic slice of Hayes Valley, San Francisco.

28 curb segments (one per block face) across 14 street blocks on 6 streets
(Hayes, Fell, Grove, Oak, Octavia, Laguna), each side modeled separately,
with rule profiles that
mirror real SF curb regimes: metered commercial corridors, residential permit
(RPP Area S), street cleaning days per side, loading zones, overnight
prohibitions, and one intentionally unknown block.

Coordinates are invented but geographically plausible; the schema and
pipeline are identical to what citywide ingestion would use.
"""
from __future__ import annotations

# --- Street grid (lon for N-S avenues, lat for E-W streets) ---------------
AVENUES = {  # west of Van Ness, ordered east -> west
    "Franklin St": -122.4214,
    "Gough St": -122.4231,
    "Octavia Blvd": -122.4246,
    "Laguna St": -122.4263,
    "Buchanan St": -122.4280,
}
STREETS = {  # ordered north -> south
    "Grove St": 37.7777,
    "Hayes St": 37.7767,
    "Fell St": 37.7757,
    "Oak St": 37.7747,
}

CURB_OFFSET = 0.000065  # ~7m: half street width
END_TRIM = 0.00018      # keep clear of intersections

NEIGHBORHOOD = "Hayes Valley"

# --- Rule profiles ----------------------------------------------------------
# Each profile is a list of (sign_label, raw_text, [rule dicts]).
# One ParkingSign row is created per (label, raw_text) group; its rules are
# materialized into parking_rules referencing that sign.

WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI"]
MON_SAT = WEEKDAYS + ["SAT"]


def _cleaning(day: str, start: str, end: str) -> tuple:
    pretty = {"MON": "MONDAY", "TUE": "TUESDAY", "WED": "WEDNESDAY",
              "THU": "THURSDAY", "FRI": "FRIDAY", "SAT": "SATURDAY"}[day]
    return (
        "cleaning",
        f"STREET CLEANING — NO PARKING {pretty} {start} TO {end} — EXCEPT HOLIDAYS",
        [{
            "type": "STREET_CLEANING", "days": [day],
            "start_time": start, "end_time": end,
            "exceptions": ["CITY_HOLIDAY"], "source": "SEED", "confidence": 0.95,
        }],
    )


METER_SIGN = (
    "meter",
    "PAY AT METER MON-SAT 9AM-6PM — 2 HOUR PARKING",
    [{
        "type": "METERED", "days": MON_SAT,
        "start_time": "09:00", "end_time": "18:00",
        "max_duration_minutes": 120, "source": "SEED", "confidence": 0.97,
    }],
)

PERMIT_VISITOR_SIGN = (
    "permit",
    "RESIDENTIAL PERMIT PARKING AREA S — 2 HOUR LIMIT 8AM-6PM MON-FRI — EXCEPT VEHICLES WITH AREA S PERMIT",
    [{
        "type": "PERMIT_ONLY", "days": WEEKDAYS,
        "start_time": "08:00", "end_time": "18:00",
        "permit_zone": "S", "max_duration_minutes": 120,
        "source": "SEED", "confidence": 0.94,
    }],
)

PERMIT_STRICT_SIGN = (
    "permit",
    "PERMIT PARKING ONLY AREA S — 8AM-6PM MON-FRI — VEHICLES WITHOUT PERMIT TOWED",
    [{
        "type": "PERMIT_ONLY", "days": WEEKDAYS,
        "start_time": "08:00", "end_time": "18:00",
        "permit_zone": "S", "source": "SEED", "confidence": 0.92,
    }],
)

LOADING_SIGN = (
    "loading",
    "YELLOW ZONE — COMMERCIAL LOADING ONLY MON-FRI 7AM-6PM — 30 MIN LIMIT",
    [{
        "type": "LOADING_ZONE", "days": WEEKDAYS,
        "start_time": "07:00", "end_time": "18:00",
        "max_duration_minutes": 30, "source": "SEED", "confidence": 0.9,
    }],
)

OVERNIGHT_SIGN = (
    "no-parking",
    "TOW-AWAY — NO PARKING 10PM TO 6AM EVERY DAY",
    [{
        "type": "NO_PARKING", "days": None,
        "start_time": "22:00", "end_time": "06:00",
        "source": "SEED", "confidence": 0.96,
    }],
)

FREE_SIGN = (
    "free",
    "UNRESTRICTED PARKING — NO METER",
    [{
        "type": "FREE_PARKING", "days": None,
        "start_time": None, "end_time": None,
        "source": "SEED", "confidence": 0.85,
    }],
)

GREEN_ZONE_SIGN = (
    "green",
    "GREEN ZONE — 30 MINUTE PARKING 9AM-6PM MON-SAT",
    [{
        "type": "MAX_DURATION", "days": MON_SAT,
        "start_time": "09:00", "end_time": "18:00",
        "max_duration_minutes": 30, "source": "SEED", "confidence": 0.91,
    }],
)

PROFILES: dict[str, list[tuple]] = {
    "commercial_tue": [METER_SIGN, _cleaning("TUE", "10:00", "12:00")],
    "commercial_wed": [METER_SIGN, _cleaning("WED", "10:00", "12:00")],
    "commercial_loading": [METER_SIGN, _cleaning("TUE", "10:00", "12:00"), LOADING_SIGN],
    "permit_visitor_mon": [PERMIT_VISITOR_SIGN, _cleaning("MON", "08:00", "10:00")],
    "permit_visitor_thu": [PERMIT_VISITOR_SIGN, _cleaning("THU", "08:00", "10:00")],
    "permit_strict": [PERMIT_STRICT_SIGN, _cleaning("THU", "12:00", "14:00")],
    "overnight_tow": [OVERNIGHT_SIGN, FREE_SIGN, _cleaning("WED", "12:00", "14:00")],
    "free_fri": [FREE_SIGN, _cleaning("FRI", "09:00", "11:00")],
    "green_zone": [GREEN_ZONE_SIGN, _cleaning("MON", "10:00", "12:00")],
    "unknown": [],
}

# --- Block faces ------------------------------------------------------------
# (street, from_avenue, to_avenue, side, profile)
EW_BLOCK_FACES: list[tuple[str, str, str, str, str]] = [
    # Hayes St: the commercial corridor
    ("Hayes St", "Franklin St", "Gough St", "N", "commercial_tue"),
    ("Hayes St", "Franklin St", "Gough St", "S", "commercial_wed"),
    ("Hayes St", "Gough St", "Octavia Blvd", "N", "commercial_loading"),
    ("Hayes St", "Gough St", "Octavia Blvd", "S", "commercial_wed"),
    ("Hayes St", "Octavia Blvd", "Laguna St", "N", "commercial_tue"),
    ("Hayes St", "Octavia Blvd", "Laguna St", "S", "commercial_loading"),
    ("Hayes St", "Laguna St", "Buchanan St", "N", "commercial_tue"),
    ("Hayes St", "Laguna St", "Buchanan St", "S", "green_zone"),
    # Grove St: residential permit
    ("Grove St", "Gough St", "Octavia Blvd", "N", "permit_visitor_mon"),
    ("Grove St", "Gough St", "Octavia Blvd", "S", "permit_visitor_thu"),
    ("Grove St", "Octavia Blvd", "Laguna St", "N", "permit_visitor_mon"),
    ("Grove St", "Octavia Blvd", "Laguna St", "S", "unknown"),
    # Fell St: mixed
    ("Fell St", "Gough St", "Octavia Blvd", "N", "free_fri"),
    ("Fell St", "Gough St", "Octavia Blvd", "S", "overnight_tow"),
    ("Fell St", "Octavia Blvd", "Laguna St", "N", "free_fri"),
    ("Fell St", "Octavia Blvd", "Laguna St", "S", "permit_visitor_mon"),
    # Oak St: strict permit blocks
    ("Oak St", "Gough St", "Octavia Blvd", "N", "permit_strict"),
    ("Oak St", "Gough St", "Octavia Blvd", "S", "permit_strict"),
    ("Oak St", "Octavia Blvd", "Laguna St", "N", "permit_visitor_thu"),
    ("Oak St", "Octavia Blvd", "Laguna St", "S", "overnight_tow"),
]

# (avenue, from_street, to_street, side, profile)
NS_BLOCK_FACES: list[tuple[str, str, str, str, str]] = [
    ("Octavia Blvd", "Grove St", "Hayes St", "E", "overnight_tow"),
    ("Octavia Blvd", "Grove St", "Hayes St", "W", "green_zone"),
    ("Octavia Blvd", "Hayes St", "Fell St", "E", "commercial_tue"),
    ("Octavia Blvd", "Hayes St", "Fell St", "W", "free_fri"),
    ("Laguna St", "Grove St", "Hayes St", "E", "permit_visitor_mon"),
    ("Laguna St", "Grove St", "Hayes St", "W", "permit_visitor_thu"),
    ("Laguna St", "Hayes St", "Fell St", "E", "permit_strict"),
    ("Laguna St", "Hayes St", "Fell St", "W", "unknown"),
]


def _slug(s: str) -> str:
    return s.lower().replace(" ", "-").replace(".", "")


def build_segments() -> list[dict]:
    segments: list[dict] = []
    for street, ave_a, ave_b, side, profile in EW_BLOCK_FACES:
        lat = STREETS[street] + (CURB_OFFSET if side == "N" else -CURB_OFFSET)
        lon_a, lon_b = sorted((AVENUES[ave_a], AVENUES[ave_b]))
        coords = [[lon_a + END_TRIM, lat], [lon_b - END_TRIM, lat]]
        segments.append(_segment(street, ave_a, ave_b, side, profile, coords))
    for avenue, st_a, st_b, side, profile in NS_BLOCK_FACES:
        lon = AVENUES[avenue] + (CURB_OFFSET if side == "E" else -CURB_OFFSET)
        lat_a, lat_b = sorted((STREETS[st_a], STREETS[st_b]))
        coords = [[lon, lat_a + END_TRIM], [lon, lat_b - END_TRIM]]
        segments.append(_segment(avenue, st_a, st_b, side, profile, coords))
    return segments


def _segment(street, cross_a, cross_b, side, profile, coords) -> dict:
    seg_id = f"seg-{_slug(street)}-{_slug(cross_a)}-{_slug(cross_b)}-{side.lower()}"
    return {
        "id": seg_id,
        "street_name": street,
        "side_of_street": side,
        "neighborhood": NEIGHBORHOOD,
        "block_label": f"{street} ({cross_a} to {cross_b}), {side} side",
        "geometry": {"type": "LineString", "coordinates": coords},
        "profile": profile,
        "meta": {"profile": profile, "demo": True},
    }


def sign_svg(raw_text: str, label: str) -> str:
    """A simple printable sign placeholder so the demo gallery looks real."""
    color = {
        "cleaning": "#c0392b", "no-parking": "#c0392b", "permit": "#1a5276",
        "meter": "#1e8449", "loading": "#b9770e", "free": "#1e8449",
        "green": "#1e8449",
    }.get(label, "#922b21")
    lines = []
    words = raw_text.split(" — ")
    y = 60
    for chunk in words:
        for part in [chunk[i:i + 22] for i in range(0, len(chunk), 22)]:
            lines.append(
                f'<text x="150" y="{y}" text-anchor="middle" '
                f'font-family="Arial Black, Arial" font-size="18" fill="{color}">{part}</text>'
            )
            y += 26
    body = "\n".join(lines)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="{h}">'
        '<rect width="300" height="{h}" fill="#fdfefe" stroke="{c}" stroke-width="8" rx="10"/>'
        "{body}</svg>"
    ).format(h=max(y + 20, 160), c=color, body=body)
