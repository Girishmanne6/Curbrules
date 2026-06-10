"""API schemas for curb segments and signs."""
from datetime import datetime

from pydantic import BaseModel, Field

from .rules import ParkingRuleDSL


class CurbSegmentOut(BaseModel):
    id: str
    street_name: str
    side_of_street: str
    neighborhood: str
    block_label: str | None = None
    geometry: dict  # GeoJSON LineString
    meta: dict | None = None
    rule_count: int = 0


class CurbSegmentFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[dict] = Field(default_factory=list)


class RuleOut(BaseModel):
    id: str
    curb_segment_id: str
    sign_id: str | None = None
    rule: ParkingRuleDSL


class SignOut(BaseModel):
    id: str
    curb_segment_id: str
    image_url: str
    raw_text: str | None = None
    extracted_rules_json: list | None = None
    confidence: float | None = None
    status: str
    error: str | None = None
    created_at: datetime


class DemoScenario(BaseModel):
    id: str
    title: str
    description: str
    curb_segment_id: str
    at: datetime
    has_permit: bool = False
    is_loading: bool = False
    intended_duration_minutes: int | None = None
    expected_status: str
