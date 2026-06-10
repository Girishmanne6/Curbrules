"""The parking rule DSL.

Every parking restriction — whether seeded or AI-extracted from a sign photo —
is normalized into this one schema. The AI layer may only *produce* these
objects; the deterministic legality engine is the only thing that *interprets*
them.
"""
from datetime import date, time
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class RuleType(str, Enum):
    NO_PARKING = "NO_PARKING"
    STREET_CLEANING = "STREET_CLEANING"
    METERED = "METERED"
    PERMIT_ONLY = "PERMIT_ONLY"
    LOADING_ZONE = "LOADING_ZONE"
    MAX_DURATION = "MAX_DURATION"
    FREE_PARKING = "FREE_PARKING"


class DayOfWeek(str, Enum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


# Python weekday() -> DayOfWeek
WEEKDAY_TO_DAY = [
    DayOfWeek.MON,
    DayOfWeek.TUE,
    DayOfWeek.WED,
    DayOfWeek.THU,
    DayOfWeek.FRI,
    DayOfWeek.SAT,
    DayOfWeek.SUN,
]


class RuleException(str, Enum):
    CITY_HOLIDAY = "CITY_HOLIDAY"
    SUNDAY = "SUNDAY"


class RuleSource(str, Enum):
    SIGN_PHOTO = "SIGN_PHOTO"
    SEED = "SEED"
    MANUAL = "MANUAL"


# Default priorities per rule type. Higher wins.
DEFAULT_PRIORITY: dict[RuleType, int] = {
    RuleType.NO_PARKING: 100,
    RuleType.STREET_CLEANING: 100,
    RuleType.LOADING_ZONE: 80,
    RuleType.PERMIT_ONLY: 60,
    RuleType.MAX_DURATION: 50,
    RuleType.METERED: 40,
    RuleType.FREE_PARKING: 10,
}


class ParkingRuleDSL(BaseModel):
    """One normalized parking rule.

    Time semantics:
    - ``days`` empty/None means "every day".
    - ``start_time``/``end_time`` both None means "all day".
    - ``start_time > end_time`` means an overnight window: it starts on a
      matched day and wraps past midnight into the next day
      (e.g. TUE 22:00 -> 06:00 covers TUE 22:00 through WED 06:00).
    """

    type: RuleType
    days: list[DayOfWeek] | None = None
    start_time: time | None = None
    end_time: time | None = None
    effective_start_date: date | None = None
    effective_end_date: date | None = None
    exceptions: list[RuleException] = Field(default_factory=list)
    max_duration_minutes: int | None = Field(default=None, gt=0)
    permit_zone: str | None = None
    priority: int | None = None
    source: RuleSource = RuleSource.SIGN_PHOTO
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    notes: str | None = None

    @field_validator("days", mode="before")
    @classmethod
    def _normalize_days(cls, v):
        if v is None:
            return None
        if isinstance(v, list):
            return [d.upper()[:3] if isinstance(d, str) else d for d in v]
        return v

    @model_validator(mode="after")
    def _apply_defaults(self) -> "ParkingRuleDSL":
        if self.priority is None:
            self.priority = DEFAULT_PRIORITY[self.type]
        # A time window must be fully specified or fully absent.
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("start_time and end_time must both be set or both be null")
        if self.type == RuleType.MAX_DURATION and self.max_duration_minutes is None:
            raise ValueError("MAX_DURATION rules require max_duration_minutes")
        return self

    @property
    def is_overnight(self) -> bool:
        return (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        )

    def applies_to_day(self, day: DayOfWeek) -> bool:
        return not self.days or day in self.days

    def human_window(self) -> str:
        days = "every day" if not self.days else "/".join(d.value for d in self.days)
        if self.start_time is None:
            return f"{days}, all day"
        fmt = lambda t: t.strftime("%I:%M %p").lstrip("0")  # noqa: E731
        return f"{days} {fmt(self.start_time)}-{fmt(self.end_time)}"
