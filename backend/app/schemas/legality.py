"""Request/response schemas for the legality engine."""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from .rules import ParkingRuleDSL


class LegalityStatus(str, Enum):
    LEGAL = "LEGAL"
    ILLEGAL = "ILLEGAL"
    CAUTION = "CAUTION"
    UNKNOWN = "UNKNOWN"


class VehicleContext(BaseModel):
    has_permit: bool = False
    permit_zone: str | None = None
    is_loading: bool = False
    intended_duration_minutes: int | None = Field(default=None, gt=0)


class LegalityRequest(BaseModel):
    curb_segment_id: str
    at: datetime = Field(description="Datetime to evaluate (naive = local SF time)")
    vehicle: VehicleContext = Field(default_factory=VehicleContext)


class ActiveRule(BaseModel):
    rule: ParkingRuleDSL
    rule_id: str | None = None
    sign_id: str | None = None
    verdict_contribution: str  # how this rule affected the verdict


class NextRuleChange(BaseModel):
    at: datetime
    description: str


class TimelineResponse(BaseModel):
    """Bulk statuses for every curb segment across a series of time steps."""

    steps: list[datetime]
    step_minutes: int
    segments: dict[str, list[LegalityStatus]]  # segment_id -> status per step


class FindParkingRequest(BaseModel):
    at: datetime | None = None  # default: now (local)
    duration_minutes: int = Field(default=120, gt=0, le=24 * 60)
    vehicle: VehicleContext = Field(default_factory=VehicleContext)


class FindParkingCandidate(BaseModel):
    curb_segment_id: str
    street_name: str
    block_label: str | None
    legal_for_window: bool
    status_now: LegalityStatus
    minutes_until_restriction: float | None  # None = nothing upcoming in horizon
    reason: str


class FindParkingResponse(BaseModel):
    at: datetime
    duration_minutes: int
    candidates: list[FindParkingCandidate]  # best first


class LegalityResponse(BaseModel):
    status: LegalityStatus
    reason: str
    active_rules: list[ActiveRule] = Field(default_factory=list)
    next_rule_change: NextRuleChange | None = None
    explanation_steps: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    requires_payment: bool = False
    max_duration_minutes: int | None = None
    source_sign_ids: list[str] = Field(default_factory=list)
    evaluated_at: datetime
    curb_segment_id: str
