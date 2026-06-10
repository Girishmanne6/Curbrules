from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import CurbSegment
from ..schemas.legality import (
    FindParkingCandidate,
    FindParkingRequest,
    FindParkingResponse,
    LegalityRequest,
    LegalityResponse,
    LegalityStatus,
    TimelineResponse,
)
from ..services.legality_engine import minutes_until_prohibited, quick_status
from .deps import evaluate_segment, load_rule_records

router = APIRouter(prefix="/legality", tags=["legality"])


def _local_now() -> datetime:
    tz = ZoneInfo(get_settings().local_timezone)
    return datetime.now(tz).replace(tzinfo=None)


def _as_local_naive(dt: datetime | None) -> datetime:
    if dt is None:
        return _local_now()
    if dt.tzinfo is not None:
        return dt.astimezone(ZoneInfo(get_settings().local_timezone)).replace(tzinfo=None)
    return dt


@router.post(
    "/check",
    response_model=LegalityResponse,
    summary="Deterministic legality verdict for a curb segment at a point in time",
)
def check_legality(request: LegalityRequest, db: Session = Depends(get_db)):
    if db.get(CurbSegment, request.curb_segment_id) is None:
        raise HTTPException(404, f"Curb segment {request.curb_segment_id} not found")
    return evaluate_segment(db, request.curb_segment_id, request.at, request.vehicle)


@router.get(
    "/timeline",
    response_model=TimelineResponse,
    summary="Bulk legality statuses for all segments across a time range (map scrubbing)",
)
def legality_timeline(
    start: datetime | None = Query(default=None, description="Default: now, floored to the hour"),
    hours: int = Query(default=24, ge=1, le=168),
    step_minutes: int = Query(default=30, ge=5, le=240),
    db: Session = Depends(get_db),
):
    base = _as_local_naive(start).replace(minute=0, second=0, microsecond=0)
    n_steps = (hours * 60) // step_minutes + 1
    steps = [base + timedelta(minutes=i * step_minutes) for i in range(n_steps)]

    segments: dict[str, list[LegalityStatus]] = {}
    for (segment_id,) in db.query(CurbSegment.id).all():
        records = load_rule_records(db, segment_id)
        segments[segment_id] = [quick_status(records, step) for step in steps]
    return TimelineResponse(steps=steps, step_minutes=step_minutes, segments=segments)


@router.post(
    "/find",
    response_model=FindParkingResponse,
    summary="Rank curb segments that stay legal for an intended parking window",
)
def find_parking(request: FindParkingRequest, db: Session = Depends(get_db)):
    at = _as_local_naive(request.at)
    vehicle = request.vehicle.model_copy(
        update={"intended_duration_minutes": request.duration_minutes}
    )

    candidates: list[FindParkingCandidate] = []
    for segment in db.query(CurbSegment).all():
        records = load_rule_records(db, segment.id)
        verdict = evaluate_segment(db, segment.id, at, vehicle)
        until = minutes_until_prohibited(records, at, vehicle)
        candidates.append(
            FindParkingCandidate(
                curb_segment_id=segment.id,
                street_name=segment.street_name,
                block_label=segment.block_label,
                legal_for_window=verdict.status == LegalityStatus.LEGAL,
                status_now=verdict.status,
                minutes_until_restriction=until,
                reason=verdict.reason,
            )
        )

    # Best first: fully legal for the window, then most breathing room.
    candidates.sort(
        key=lambda c: (
            not c.legal_for_window,
            -(c.minutes_until_restriction if c.minutes_until_restriction is not None else 10**9),
        )
    )
    return FindParkingResponse(at=at, duration_minutes=request.duration_minutes, candidates=candidates)
