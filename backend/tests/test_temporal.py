"""Temporal matching: day/time windows, overnight wraps, holiday exceptions."""
from datetime import date, datetime

from app.schemas.rules import ParkingRuleDSL
from app.services import temporal

# 2026-06-16 is a Tuesday.
TUE_1035 = datetime(2026, 6, 16, 10, 35)
TUE_0930 = datetime(2026, 6, 16, 9, 30)
WED_1035 = datetime(2026, 6, 17, 10, 35)

CLEANING = ParkingRuleDSL.model_validate(
    {
        "type": "STREET_CLEANING",
        "days": ["TUE"],
        "start_time": "10:00",
        "end_time": "12:00",
        "exceptions": ["CITY_HOLIDAY"],
    }
)

OVERNIGHT = ParkingRuleDSL.model_validate(
    {"type": "NO_PARKING", "days": None, "start_time": "22:00", "end_time": "06:00"}
)

ALL_DAY_SAT = ParkingRuleDSL.model_validate(
    {"type": "NO_PARKING", "days": ["SAT"], "start_time": None, "end_time": None}
)

no_holidays = lambda d: False  # noqa: E731


class TestDayTimeMatching:
    def test_active_inside_window(self):
        assert temporal.is_active(CLEANING, TUE_1035, no_holidays)

    def test_inactive_before_window(self):
        assert not temporal.is_active(CLEANING, TUE_0930, no_holidays)

    def test_inactive_wrong_day(self):
        assert not temporal.is_active(CLEANING, WED_1035, no_holidays)

    def test_window_boundaries_are_half_open(self):
        assert temporal.is_active(CLEANING, datetime(2026, 6, 16, 10, 0), no_holidays)
        assert not temporal.is_active(CLEANING, datetime(2026, 6, 16, 12, 0), no_holidays)

    def test_all_day_rule_with_day_filter(self):
        assert temporal.is_active(ALL_DAY_SAT, datetime(2026, 6, 20, 3, 0), no_holidays)  # Sat
        assert not temporal.is_active(ALL_DAY_SAT, datetime(2026, 6, 21, 3, 0), no_holidays)  # Sun

    def test_effective_date_range(self):
        rule = CLEANING.model_copy(
            update={"effective_start_date": date(2026, 7, 1)}
        )
        assert not temporal.is_active(rule, TUE_1035, no_holidays)


class TestOvernightWindows:
    def test_active_before_midnight(self):
        assert temporal.is_active(OVERNIGHT, datetime(2026, 6, 16, 23, 0), no_holidays)

    def test_active_after_midnight_anchored_to_previous_day(self):
        assert temporal.is_active(OVERNIGHT, datetime(2026, 6, 17, 4, 0), no_holidays)

    def test_inactive_midday(self):
        assert not temporal.is_active(OVERNIGHT, datetime(2026, 6, 17, 12, 0), no_holidays)

    def test_overnight_with_day_anchor(self):
        # FRI 22:00 -> SAT 06:00 only
        rule = OVERNIGHT.model_copy(update={"days": ["FRI"]})
        assert temporal.is_active(rule, datetime(2026, 6, 20, 2, 0), no_holidays)  # Sat 2 AM
        assert not temporal.is_active(rule, datetime(2026, 6, 21, 2, 0), no_holidays)  # Sun 2 AM
        assert not temporal.is_active(rule, datetime(2026, 6, 19, 21, 0), no_holidays)  # Fri 9 PM

    def test_overnight_window_bounds(self):
        win = temporal.active_window(OVERNIGHT, datetime(2026, 6, 17, 4, 0), no_holidays)
        assert win == (datetime(2026, 6, 16, 22, 0), datetime(2026, 6, 17, 6, 0))


class TestHolidayException:
    holiday_on_tue = staticmethod(lambda d: d == date(2026, 6, 16))

    def test_rule_suspended_on_holiday(self):
        assert not temporal.is_active(CLEANING, TUE_1035, self.holiday_on_tue)

    def test_rule_without_exception_still_applies_on_holiday(self):
        rule = CLEANING.model_copy(update={"exceptions": []})
        assert temporal.is_active(rule, TUE_1035, self.holiday_on_tue)

    def test_builtin_placeholder_calendar(self):
        from app.services.holidays import is_city_holiday

        assert is_city_holiday(date(2026, 12, 25))
        assert is_city_holiday(date(2026, 11, 26))  # Thanksgiving (4th Thu)
        assert not is_city_holiday(date(2026, 6, 16))


class TestNextTransition:
    def test_next_start_from_before_window(self):
        result = temporal.next_transition([CLEANING], TUE_0930, holiday=no_holidays)
        assert result is not None
        at, rule, kind = result
        assert at == datetime(2026, 6, 16, 10, 0)
        assert kind == "starts"

    def test_next_end_from_inside_window(self):
        at, _, kind = temporal.next_transition([CLEANING], TUE_1035, holiday=no_holidays)
        assert at == datetime(2026, 6, 16, 12, 0)
        assert kind == "ends"

    def test_skips_holiday_suspended_windows(self):
        # Tuesday Jun 16 is a holiday -> next cleaning window is Jun 23.
        at, _, kind = temporal.next_transition(
            [CLEANING], TUE_0930, holiday=self_holiday
        )
        assert at == datetime(2026, 6, 23, 10, 0)
        assert kind == "starts"

    def test_earliest_across_rules(self):
        at, rule, _ = temporal.next_transition(
            [CLEANING, OVERNIGHT], datetime(2026, 6, 16, 13, 0), holiday=no_holidays
        )
        assert at == datetime(2026, 6, 16, 22, 0)
        assert rule.type.value == "NO_PARKING"


self_holiday = lambda d: d == date(2026, 6, 16)  # noqa: E731
