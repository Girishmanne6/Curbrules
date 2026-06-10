"""Temporal matching for parking rules.

All functions are pure: they take naive local datetimes plus an injectable
holiday provider, and never touch the database. This is what makes the
legality engine deterministic and trivially unit-testable.
"""
from datetime import date, datetime, time, timedelta

from ..schemas.rules import (
    WEEKDAY_TO_DAY,
    ParkingRuleDSL,
    RuleException,
)
from .holidays import HolidayProvider, is_city_holiday

HORIZON_DAYS = 14  # how far ahead we search for the next rule change


def _in_effective_dates(rule: ParkingRuleDSL, d: date) -> bool:
    if rule.effective_start_date and d < rule.effective_start_date:
        return False
    if rule.effective_end_date and d > rule.effective_end_date:
        return False
    return True


def _excepted_on(rule: ParkingRuleDSL, d: date, holiday: HolidayProvider) -> bool:
    """True if the rule is suspended on this date (its anchor day)."""
    if RuleException.CITY_HOLIDAY in rule.exceptions and holiday(d):
        return True
    if RuleException.SUNDAY in rule.exceptions and d.weekday() == 6:
        return True
    return False


def window_on_day(
    rule: ParkingRuleDSL, anchor: date, holiday: HolidayProvider = is_city_holiday
) -> tuple[datetime, datetime] | None:
    """The concrete [start, end) window the rule produces when anchored to
    ``anchor``. Overnight windows wrap into the next calendar day. Returns
    None if the rule does not apply on that day.
    """
    if not rule.applies_to_day(WEEKDAY_TO_DAY[anchor.weekday()]):
        return None
    if not _in_effective_dates(rule, anchor):
        return None
    if _excepted_on(rule, anchor, holiday):
        return None

    if rule.start_time is None:  # all-day rule
        start = datetime.combine(anchor, time.min)
        end = start + timedelta(days=1)
        return (start, end)

    start = datetime.combine(anchor, rule.start_time)
    if rule.is_overnight:
        end = datetime.combine(anchor + timedelta(days=1), rule.end_time)
    else:
        end = datetime.combine(anchor, rule.end_time)
    return (start, end)


def active_window(
    rule: ParkingRuleDSL, at: datetime, holiday: HolidayProvider = is_city_holiday
) -> tuple[datetime, datetime] | None:
    """The window containing ``at`` if the rule is active, else None.

    Checks windows anchored both today and yesterday so overnight windows
    that started yesterday are matched correctly.
    """
    for anchor in (at.date(), at.date() - timedelta(days=1)):
        win = window_on_day(rule, anchor, holiday)
        if win and win[0] <= at < win[1]:
            return win
    return None


def is_active(
    rule: ParkingRuleDSL, at: datetime, holiday: HolidayProvider = is_city_holiday
) -> bool:
    return active_window(rule, at, holiday) is not None


def upcoming_windows(
    rule: ParkingRuleDSL,
    after: datetime,
    horizon_days: int = HORIZON_DAYS,
    holiday: HolidayProvider = is_city_holiday,
) -> list[tuple[datetime, datetime]]:
    """All concrete windows of this rule that end after ``after`` within the
    horizon, ordered by start time.
    """
    windows = []
    for offset in range(-1, horizon_days + 1):
        anchor = after.date() + timedelta(days=offset)
        win = window_on_day(rule, anchor, holiday)
        if win and win[1] > after:
            windows.append(win)
    return windows


def next_transition(
    rules: list[ParkingRuleDSL],
    after: datetime,
    horizon_days: int = HORIZON_DAYS,
    holiday: HolidayProvider = is_city_holiday,
) -> tuple[datetime, ParkingRuleDSL, str] | None:
    """The earliest moment after ``after`` at which any rule's window starts
    or ends. Returns (datetime, rule, "starts"|"ends") or None.
    """
    best: tuple[datetime, ParkingRuleDSL, str] | None = None
    for rule in rules:
        for start, end in upcoming_windows(rule, after, horizon_days, holiday):
            # An all-day, every-day rule has no meaningful transitions.
            if rule.start_time is None and not rule.days:
                continue
            for moment, kind in ((start, "starts"), (end, "ends")):
                if moment > after and (best is None or moment < best[0]):
                    best = (moment, rule, kind)
    return best


def first_violation_start(
    prohibitive_windows: list[tuple[datetime, datetime, ParkingRuleDSL]],
    at: datetime,
    duration_minutes: int,
) -> tuple[datetime, ParkingRuleDSL] | None:
    """If a stay of ``duration_minutes`` starting at ``at`` overlaps any
    prohibitive window, return the earliest overlap start and its rule.
    """
    leave = at + timedelta(minutes=duration_minutes)
    best: tuple[datetime, ParkingRuleDSL] | None = None
    for start, end, rule in prohibitive_windows:
        overlap_start = max(start, at)
        if overlap_start < leave and overlap_start < end:
            if best is None or overlap_start < best[0]:
                best = (overlap_start, rule)
    return best
