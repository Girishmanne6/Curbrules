from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CurbSegment, ParkingRule
from ..schemas.legality import LegalityResponse, VehicleContext
from ..schemas.rules import ParkingRuleDSL
from ..services.legality_engine import RuleRecord, evaluate


def get_segment_or_404(segment_id: str, db: Session = Depends(get_db)) -> CurbSegment:
    segment = db.get(CurbSegment, segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail=f"Curb segment {segment_id} not found")
    return segment


def load_rule_records(db: Session, segment_id: str) -> list[RuleRecord]:
    rows = (
        db.query(ParkingRule)
        .filter(ParkingRule.curb_segment_id == segment_id)
        .order_by(ParkingRule.priority.desc())
        .all()
    )
    return [
        RuleRecord(
            rule=ParkingRuleDSL.model_validate(row.payload),
            rule_id=row.id,
            sign_id=row.sign_id,
        )
        for row in rows
    ]


def evaluate_segment(db: Session, segment_id: str, at, vehicle: VehicleContext | None = None) -> LegalityResponse:
    return evaluate(load_rule_records(db, segment_id), at, vehicle, curb_segment_id=segment_id)
