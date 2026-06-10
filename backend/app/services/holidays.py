"""City holiday provider (placeholder).

A deliberately simple, injectable boundary: the legality engine only asks
"is this date a city holiday?". Swapping in a real SF holiday calendar (or an
API-backed provider) later requires no engine changes.
"""
from datetime import date
from typing import Callable

HolidayProvider = Callable[[date], bool]

# Fixed-date placeholder set (month, day). Street cleaning in SF is suspended
# on observed city holidays; this is intentionally a stub for the MVP.
_FIXED_HOLIDAYS: set[tuple[int, int]] = {
    (1, 1),    # New Year's Day
    (7, 4),    # Independence Day
    (11, 11),  # Veterans Day
    (12, 25),  # Christmas Day
}


def is_city_holiday(d: date) -> bool:
    if (d.month, d.day) in _FIXED_HOLIDAYS:
        return True
    # Thanksgiving: 4th Thursday of November
    if d.month == 11 and d.weekday() == 3 and 22 <= d.day <= 28:
        return True
    return False
