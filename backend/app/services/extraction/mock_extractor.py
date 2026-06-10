"""Deterministic mock extractor.

Used in tests and when no OPENAI_API_KEY is configured, so the full
upload -> extract -> rules pipeline is demoable offline. It keys off the
filename/hint so demos are predictable.
"""
from .base import ExtractionResult
from ...schemas.rules import ParkingRuleDSL

_TEMPLATES: dict[str, dict] = {
    "cleaning": {
        "raw_text": "STREET CLEANING — NO PARKING TUESDAY 10AM TO 12 NOON",
        "rules": [
            {
                "type": "STREET_CLEANING",
                "days": ["TUE"],
                "start_time": "10:00",
                "end_time": "12:00",
                "exceptions": ["CITY_HOLIDAY"],
                "source": "SIGN_PHOTO",
                "confidence": 0.93,
            }
        ],
        "confidence": 0.93,
    },
    "permit": {
        "raw_text": "RESIDENTIAL PERMIT PARKING AREA S — 2 HOUR LIMIT 8AM-6PM MON-FRI EXCEPT VEHICLES WITH AREA S PERMIT",
        "rules": [
            {
                "type": "PERMIT_ONLY",
                "days": ["MON", "TUE", "WED", "THU", "FRI"],
                "start_time": "08:00",
                "end_time": "18:00",
                "permit_zone": "S",
                "max_duration_minutes": 120,
                "source": "SIGN_PHOTO",
                "confidence": 0.9,
            }
        ],
        "confidence": 0.9,
    },
    "meter": {
        "raw_text": "PAY AT METER MON-SAT 9AM-6PM — 2 HOUR PARKING",
        "rules": [
            {
                "type": "METERED",
                "days": ["MON", "TUE", "WED", "THU", "FRI", "SAT"],
                "start_time": "09:00",
                "end_time": "18:00",
                "max_duration_minutes": 120,
                "source": "SIGN_PHOTO",
                "confidence": 0.92,
            }
        ],
        "confidence": 0.92,
    },
    "loading": {
        "raw_text": "YELLOW ZONE — COMMERCIAL LOADING ONLY MON-FRI 7AM-6PM 30 MIN LIMIT",
        "rules": [
            {
                "type": "LOADING_ZONE",
                "days": ["MON", "TUE", "WED", "THU", "FRI"],
                "start_time": "07:00",
                "end_time": "18:00",
                "max_duration_minutes": 30,
                "source": "SIGN_PHOTO",
                "confidence": 0.88,
            }
        ],
        "confidence": 0.88,
    },
    "overnight": {
        "raw_text": "NO PARKING 10PM TO 6AM EVERY DAY",
        "rules": [
            {
                "type": "NO_PARKING",
                "days": None,
                "start_time": "22:00",
                "end_time": "06:00",
                "source": "SIGN_PHOTO",
                "confidence": 0.9,
            }
        ],
        "confidence": 0.9,
    },
}

_DEFAULT = {
    "raw_text": "NO PARKING ANY TIME",
    "rules": [
        {
            "type": "NO_PARKING",
            "days": None,
            "start_time": None,
            "end_time": None,
            "source": "SIGN_PHOTO",
            "confidence": 0.75,
        }
    ],
    "confidence": 0.75,
}


class MockSignRuleExtractor:
    name = "mock"

    def extract(
        self, image_bytes: bytes, content_type: str, hint: str | None = None
    ) -> ExtractionResult:
        key = (hint or "").lower()
        template = _DEFAULT
        for needle, tpl in _TEMPLATES.items():
            if needle in key:
                template = tpl
                break
        return ExtractionResult(
            raw_text=template["raw_text"],
            rules=[ParkingRuleDSL.model_validate(r) for r in template["rules"]],
            confidence=template["confidence"],
            model="mock-extractor-v1",
        )
