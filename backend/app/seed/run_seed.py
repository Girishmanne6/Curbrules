"""Idempotent database seeding: runs at startup if the DB is empty."""
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import CurbSegment, ParkingRule, ParkingSign
from ..schemas.rules import ParkingRuleDSL
from .seed_data import PROFILES, build_segments, sign_svg

settings = get_settings()


def _wkt(geometry: dict) -> str:
    pts = ", ".join(f"{lon} {lat}" for lon, lat in geometry["coordinates"])
    return f"SRID=4326;LINESTRING({pts})"


def seed_if_empty(db: Session) -> bool:
    if db.query(CurbSegment).count() > 0:
        return False

    media_dir = Path(settings.media_dir) / "seed"
    media_dir.mkdir(parents=True, exist_ok=True)

    n_signs = n_rules = 0
    for seg_data in build_segments():
        segment = CurbSegment(
            id=seg_data["id"],
            street_name=seg_data["street_name"],
            side_of_street=seg_data["side_of_street"],
            neighborhood=seg_data["neighborhood"],
            block_label=seg_data["block_label"],
            geom_geojson=seg_data["geometry"],
            geom=_wkt(seg_data["geometry"]) if settings.is_postgres else None,
            meta=seg_data["meta"],
        )
        db.add(segment)

        for label, raw_text, rule_dicts in PROFILES[seg_data["profile"]]:
            sign_id = f"sign-{uuid.uuid4().hex[:10]}"
            svg_path = media_dir / f"{sign_id}.svg"
            svg_path.write_text(sign_svg(raw_text, label), encoding="utf-8")

            validated = [ParkingRuleDSL.model_validate(r) for r in rule_dicts]
            sign = ParkingSign(
                id=sign_id,
                curb_segment_id=segment.id,
                image_url=f"/media/seed/{sign_id}.svg",
                raw_text=raw_text,
                extracted_rules_json=[
                    r.model_dump(mode="json") for r in validated
                ],
                confidence=min(r.confidence for r in validated),
                status="APPROVED",  # seed data is pre-reviewed
            )
            db.add(sign)
            n_signs += 1

            for rule in validated:
                db.add(
                    ParkingRule(
                        curb_segment_id=segment.id,
                        sign_id=sign_id,
                        rule_type=rule.type.value,
                        priority=rule.priority or 0,
                        payload=rule.model_dump(mode="json"),
                    )
                )
                n_rules += 1

    db.commit()
    print(
        f"[seed] Seeded {db.query(CurbSegment).count()} curb segments, "
        f"{n_signs} signs, {n_rules} rules."
    )
    return True
