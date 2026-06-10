from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import CurbSegment, ParkingRule, ParkingSign
from ..schemas.curbs import CurbSegmentOut, RuleOut, SignOut
from ..schemas.rules import ParkingRuleDSL
from .deps import evaluate_segment, get_segment_or_404

router = APIRouter(prefix="/curbs", tags=["curbs"])
settings = get_settings()


def _parse_bbox(bbox: str) -> tuple[float, float, float, float]:
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in bbox.split(","))
    except ValueError:
        raise HTTPException(400, "bbox must be 'minLon,minLat,maxLon,maxLat'")
    return min_lon, min_lat, max_lon, max_lat


def _intersects_bbox(geojson: dict, bbox: tuple[float, float, float, float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = bbox
    return any(
        min_lon <= lon <= max_lon and min_lat <= lat <= max_lat
        for lon, lat in geojson["coordinates"]
    )


@router.get("", summary="Curb segments as GeoJSON, optionally bbox-filtered and status-colored")
def list_curbs(
    bbox: str | None = Query(default=None, description="minLon,minLat,maxLon,maxLat"),
    at: datetime | None = Query(default=None, description="Color segments by legality at this time"),
    db: Session = Depends(get_db),
):
    query = db.query(CurbSegment)
    if bbox and settings.is_postgres:
        from sqlalchemy import func

        box = _parse_bbox(bbox)
        query = query.filter(
            func.ST_Intersects(CurbSegment.geom, func.ST_MakeEnvelope(*box, 4326))
        )
        segments = query.all()
    elif bbox:
        box = _parse_bbox(bbox)
        segments = [s for s in query.all() if _intersects_bbox(s.geom_geojson, box)]
    else:
        segments = query.all()

    eval_at = at or datetime.now(ZoneInfo(settings.local_timezone))
    features = []
    for seg in segments:
        verdict = evaluate_segment(db, seg.id, eval_at)
        features.append(
            {
                "type": "Feature",
                "id": seg.id,
                "geometry": seg.geom_geojson,
                "properties": {
                    "id": seg.id,
                    "street_name": seg.street_name,
                    "side_of_street": seg.side_of_street,
                    "neighborhood": seg.neighborhood,
                    "block_label": seg.block_label,
                    "status": verdict.status.value,
                    "reason": verdict.reason,
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


@router.get("/{segment_id}", response_model=CurbSegmentOut)
def get_curb(
    segment: CurbSegment = Depends(get_segment_or_404),
    db: Session = Depends(get_db),
):
    rule_count = (
        db.query(ParkingRule).filter(ParkingRule.curb_segment_id == segment.id).count()
    )
    return CurbSegmentOut(
        id=segment.id,
        street_name=segment.street_name,
        side_of_street=segment.side_of_street,
        neighborhood=segment.neighborhood,
        block_label=segment.block_label,
        geometry=segment.geom_geojson,
        meta=segment.meta,
        rule_count=rule_count,
    )


@router.get("/{segment_id}/rules", response_model=list[RuleOut])
def get_curb_rules(
    segment: CurbSegment = Depends(get_segment_or_404),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ParkingRule)
        .filter(ParkingRule.curb_segment_id == segment.id)
        .order_by(ParkingRule.priority.desc())
        .all()
    )
    return [
        RuleOut(
            id=row.id,
            curb_segment_id=row.curb_segment_id,
            sign_id=row.sign_id,
            rule=ParkingRuleDSL.model_validate(row.payload),
        )
        for row in rows
    ]


@router.get("/{segment_id}/signs", response_model=list[SignOut])
def get_curb_signs(
    segment: CurbSegment = Depends(get_segment_or_404),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ParkingSign)
        .filter(ParkingSign.curb_segment_id == segment.id)
        .order_by(ParkingSign.created_at)
        .all()
    )
    return [SignOut.model_validate(row, from_attributes=True) for row in rows]
