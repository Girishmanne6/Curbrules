"""AI extraction boundary: mock extractor and malformed-output validation."""
import pytest

from app.services.extraction.base import (
    ExtractionError,
    validate_extraction_payload,
)
from app.services.extraction.mock_extractor import MockSignRuleExtractor


class TestMockExtractor:
    def test_hint_drives_template(self):
        result = MockSignRuleExtractor().extract(b"img", "image/png", hint="street cleaning sign")
        assert result.rules[0].type.value == "STREET_CLEANING"
        assert result.rules[0].days[0].value == "TUE"

    def test_default_template(self):
        result = MockSignRuleExtractor().extract(b"img", "image/png")
        assert result.rules[0].type.value == "NO_PARKING"
        assert 0 <= result.confidence <= 1

    def test_overnight_template_is_valid_dsl(self):
        result = MockSignRuleExtractor().extract(b"img", "image/png", hint="overnight")
        rule = result.rules[0]
        assert rule.is_overnight


class TestMalformedPayloadValidation:
    def test_non_dict_payload_rejected(self):
        with pytest.raises(ExtractionError, match="must be an object"):
            validate_extraction_payload(["not", "a", "dict"])

    def test_unknown_rule_type_rejected(self):
        with pytest.raises(ExtractionError, match="Invalid extraction payload"):
            validate_extraction_payload(
                {
                    "raw_text": "x",
                    "rules": [{"type": "TELEPORT_ZONE"}],
                    "confidence": 0.9,
                }
            )

    def test_half_specified_time_window_rejected(self):
        with pytest.raises(ExtractionError, match="both be set"):
            validate_extraction_payload(
                {
                    "raw_text": "x",
                    "rules": [{"type": "NO_PARKING", "start_time": "10:00", "end_time": None}],
                    "confidence": 0.9,
                }
            )

    def test_out_of_range_confidence_rejected(self):
        with pytest.raises(ExtractionError):
            validate_extraction_payload({"raw_text": "x", "rules": [], "confidence": 1.7})

    def test_max_duration_requires_minutes(self):
        with pytest.raises(ExtractionError, match="max_duration_minutes"):
            validate_extraction_payload(
                {"raw_text": "x", "rules": [{"type": "MAX_DURATION"}], "confidence": 0.8}
            )

    def test_valid_payload_normalizes_days_and_priority(self):
        result = validate_extraction_payload(
            {
                "raw_text": "NO PARKING TUESDAY",
                "confidence": 0.9,
                "rules": [
                    {
                        "type": "NO_PARKING",
                        "days": ["tuesday"],  # sloppy AI output normalized to TUE
                        "start_time": "10:00",
                        "end_time": "12:00",
                    }
                ],
            }
        )
        rule = result.rules[0]
        assert rule.days[0].value == "TUE"
        assert rule.priority == 100  # default priority applied
