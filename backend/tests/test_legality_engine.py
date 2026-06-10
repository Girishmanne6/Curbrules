"""Legality engine: priority conflicts, permits, durations, next change."""
from datetime import datetime

from app.schemas.legality import LegalityStatus, VehicleContext
from app.schemas.rules import ParkingRuleDSL
from app.services.legality_engine import RuleRecord, evaluate

no_holidays = lambda d: False  # noqa: E731

# 2026-06-16 is a Tuesday.
TUE_1035 = datetime(2026, 6, 16, 10, 35)
TUE_0830 = datetime(2026, 6, 16, 8, 30)
MON_1100 = datetime(2026, 6, 15, 11, 0)


def rec(**kwargs) -> RuleRecord:
    sign_id = kwargs.pop("sign_id", None)
    return RuleRecord(rule=ParkingRuleDSL.model_validate(kwargs), sign_id=sign_id)


CLEANING = dict(type="STREET_CLEANING", days=["TUE"], start_time="10:00",
                end_time="12:00", exceptions=["CITY_HOLIDAY"])
METERED = dict(type="METERED", days=["MON", "TUE", "WED", "THU", "FRI", "SAT"],
               start_time="09:00", end_time="18:00", max_duration_minutes=120)
LOADING = dict(type="LOADING_ZONE", days=["MON", "TUE", "WED", "THU", "FRI"],
               start_time="07:00", end_time="18:00", max_duration_minutes=30)
PERMIT_STRICT = dict(type="PERMIT_ONLY", days=["MON", "TUE", "WED", "THU", "FRI"],
                     start_time="08:00", end_time="18:00", permit_zone="S")
PERMIT_VISITOR = dict(**PERMIT_STRICT, max_duration_minutes=120)


def run(records, at, vehicle=None):
    return evaluate(records, at, vehicle, curb_segment_id="seg-test", holiday=no_holidays)


class TestPriorityConflicts:
    def test_street_cleaning_overrides_metered(self):
        result = run([rec(**METERED), rec(**CLEANING)], TUE_1035)
        assert result.status == LegalityStatus.ILLEGAL
        assert "cleaning" in result.reason.lower()
        # Both rules are active, but cleaning drove the verdict.
        assert len(result.active_rules) == 2
        assert result.active_rules[0].rule.type.value == "STREET_CLEANING"
        assert result.active_rules[0].verdict_contribution == "drove verdict"

    def test_no_parking_overrides_loading_zone(self):
        result = run(
            [rec(**LOADING), rec(type="NO_PARKING", days=["TUE"], start_time="10:00", end_time="12:00")],
            TUE_1035,
        )
        assert result.status == LegalityStatus.ILLEGAL
        assert "no parking" in result.reason.lower()

    def test_loading_zone_overrides_metered_when_not_loading(self):
        result = run([rec(**METERED), rec(**LOADING)], MON_1100)
        assert result.status == LegalityStatus.ILLEGAL
        assert "loading" in result.reason.lower()

    def test_loading_zone_with_loading_context_is_legal(self):
        result = run([rec(**METERED), rec(**LOADING)], MON_1100,
                     VehicleContext(is_loading=True))
        assert result.status == LegalityStatus.LEGAL
        assert result.max_duration_minutes == 30

    def test_metered_is_legal_with_payment_flag(self):
        result = run([rec(**METERED)], MON_1100)
        assert result.status == LegalityStatus.LEGAL
        assert result.requires_payment is True
        assert result.max_duration_minutes == 120

    def test_unknown_when_no_rules(self):
        result = run([], TUE_1035)
        assert result.status == LegalityStatus.UNKNOWN
        assert result.confidence == 0.0

    def test_legal_when_rules_exist_but_none_active(self):
        result = run([rec(**CLEANING)], datetime(2026, 6, 18, 9, 0))  # Thursday
        assert result.status == LegalityStatus.LEGAL


class TestPermitLogic:
    def test_strict_permit_without_permit_is_illegal(self):
        result = run([rec(**PERMIT_STRICT)], MON_1100)
        assert result.status == LegalityStatus.ILLEGAL

    def test_strict_permit_with_permit_is_legal(self):
        result = run([rec(**PERMIT_STRICT)], MON_1100, VehicleContext(has_permit=True))
        assert result.status == LegalityStatus.LEGAL

    def test_permit_zone_mismatch_is_illegal(self):
        result = run([rec(**PERMIT_STRICT)], MON_1100,
                     VehicleContext(has_permit=True, permit_zone="Q"))
        assert result.status == LegalityStatus.ILLEGAL
        assert "mismatch" in result.reason.lower()

    def test_visitor_limit_without_permit_is_caution(self):
        result = run([rec(**PERMIT_VISITOR)], MON_1100)
        assert result.status == LegalityStatus.CAUTION
        assert result.max_duration_minutes == 120

    def test_visitor_limit_exceeded_is_illegal(self):
        result = run([rec(**PERMIT_VISITOR)], MON_1100,
                     VehicleContext(intended_duration_minutes=180))
        assert result.status == LegalityStatus.ILLEGAL

    def test_permit_outside_window_is_unrestricted(self):
        result = run([rec(**PERMIT_STRICT)], datetime(2026, 6, 15, 20, 0))
        assert result.status == LegalityStatus.LEGAL


class TestDurationLookahead:
    def test_duration_crossing_into_cleaning_is_caution(self):
        result = run([rec(**METERED), rec(**CLEANING)], TUE_0830,
                     VehicleContext(intended_duration_minutes=180))
        assert result.status == LegalityStatus.CAUTION
        assert "10:00" in result.reason
        assert any("crosses" in step for step in result.explanation_steps)

    def test_short_stay_before_cleaning_is_fine(self):
        result = run([rec(**CLEANING)], TUE_0830,
                     VehicleContext(intended_duration_minutes=60))
        assert result.status == LegalityStatus.LEGAL

    def test_duration_exceeding_meter_limit_is_illegal(self):
        result = run([rec(**METERED)], MON_1100,
                     VehicleContext(intended_duration_minutes=240))
        assert result.status == LegalityStatus.ILLEGAL
        assert "120" in result.reason


class TestNextRuleChange:
    def test_next_change_is_cleaning_start(self):
        result = run([rec(**CLEANING)], TUE_0830)
        assert result.next_rule_change is not None
        assert result.next_rule_change.at.replace(tzinfo=None) == datetime(2026, 6, 16, 10, 0)
        assert "starts" in result.next_rule_change.description

    def test_next_change_is_window_end_when_inside(self):
        result = run([rec(**CLEANING)], TUE_1035)
        assert result.next_rule_change.at.replace(tzinfo=None) == datetime(2026, 6, 16, 12, 0)
        assert "ends" in result.next_rule_change.description


class TestConfidenceAndExplanation:
    def test_low_confidence_legal_downgraded_to_caution(self):
        result = run([rec(type="FREE_PARKING", confidence=0.3)], MON_1100)
        assert result.status == LegalityStatus.CAUTION
        assert result.confidence == 0.3

    def test_explanation_steps_present(self):
        result = run([rec(**METERED), rec(**CLEANING)], TUE_1035)
        assert any("rule(s)" in s for s in result.explanation_steps)
        assert any("STREET_CLEANING" in s for s in result.explanation_steps)

    def test_source_signs_propagated(self):
        result = run([rec(**CLEANING, sign_id="sign-abc")], TUE_1035)
        assert result.source_sign_ids == ["sign-abc"]


class TestQuickStatus:
    def test_matches_full_evaluate(self):
        from app.services.legality_engine import quick_status

        records = [rec(**METERED), rec(**CLEANING)]
        for at in (TUE_0830, TUE_1035, MON_1100, datetime(2026, 6, 21, 3, 0)):
            full = run(records, at).status
            fast = quick_status(records, at, holiday=no_holidays)
            assert fast == full, f"divergence at {at}: {fast} != {full}"

    def test_unknown_for_empty(self):
        from app.services.legality_engine import quick_status

        assert quick_status([], TUE_1035, holiday=no_holidays) == LegalityStatus.UNKNOWN


class TestMinutesUntilProhibited:
    def test_minutes_until_cleaning(self):
        from app.services.legality_engine import minutes_until_prohibited

        assert minutes_until_prohibited([rec(**CLEANING)], TUE_0830, holiday=no_holidays) == 90.0

    def test_zero_when_active_now(self):
        from app.services.legality_engine import minutes_until_prohibited

        assert minutes_until_prohibited([rec(**CLEANING)], TUE_1035, holiday=no_holidays) == 0.0

    def test_none_when_nothing_prohibitive(self):
        from app.services.legality_engine import minutes_until_prohibited

        assert minutes_until_prohibited([rec(**METERED)], TUE_0830, holiday=no_holidays) is None

    def test_permit_holder_ignores_permit_windows(self):
        from app.services.legality_engine import minutes_until_prohibited

        result = minutes_until_prohibited(
            [rec(**PERMIT_STRICT)], datetime(2026, 6, 15, 6, 0),
            VehicleContext(has_permit=True), holiday=no_holidays,
        )
        assert result is None


class TestHolidayInEngine:
    def test_cleaning_suspended_on_holiday(self):
        holiday = lambda d: d == TUE_1035.date()  # noqa: E731
        result = evaluate(
            [rec(**CLEANING)], TUE_1035, curb_segment_id="seg-test", holiday=holiday
        )
        assert result.status == LegalityStatus.LEGAL
        assert any("holiday" in s.lower() for s in result.explanation_steps)
