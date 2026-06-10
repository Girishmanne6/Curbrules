"""SQLAlchemy ORM models.

On Postgres, curb geometry is a PostGIS LINESTRING (SRID 4326) used for
spatial queries (bbox lookups). A mirrored GeoJSON column is kept on all
backends so the API can serve geometry without a PostGIS round-trip and so
the SQLite dev fallback works.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import get_settings
from .db import Base

settings = get_settings()

if settings.is_postgres:
    from geoalchemy2 import Geometry

    GEOM_TYPE = Geometry(geometry_type="LINESTRING", srid=4326)
else:  # SQLite fallback: geometry only lives in the GeoJSON column
    GEOM_TYPE = Text


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CurbSegment(Base):
    __tablename__ = "curb_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    street_name: Mapped[str] = mapped_column(String(120), index=True)
    side_of_street: Mapped[str] = mapped_column(String(10))  # N/S/E/W
    neighborhood: Mapped[str] = mapped_column(String(80), index=True)
    block_label: Mapped[str | None] = mapped_column(String(120))
    geom = mapped_column(GEOM_TYPE, nullable=True)
    geom_geojson: Mapped[dict] = mapped_column(JSON)  # LineString GeoJSON
    meta: Mapped[dict | None] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    signs: Mapped[list["ParkingSign"]] = relationship(back_populates="curb_segment")
    rules: Mapped[list["ParkingRule"]] = relationship(back_populates="curb_segment")


class ParkingSign(Base):
    __tablename__ = "parking_signs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    curb_segment_id: Mapped[str] = mapped_column(
        ForeignKey("curb_segments.id"), index=True
    )
    image_url: Mapped[str] = mapped_column(String(500))
    raw_text: Mapped[str | None] = mapped_column(Text)
    extracted_rules_json: Mapped[list | None] = mapped_column(JSON)
    confidence: Mapped[float | None] = mapped_column(Float)
    # PENDING -> EXTRACTING -> EXTRACTED (awaiting review) -> APPROVED | REJECTED
    # Validation failures land in NEEDS_REVIEW; unexpected errors in FAILED.
    status: Mapped[str] = mapped_column(String(20), default="PENDING")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    curb_segment: Mapped[CurbSegment] = relationship(back_populates="signs")
    rules: Mapped[list["ParkingRule"]] = relationship(back_populates="sign")


class ParkingRule(Base):
    """Normalized rule rows: the single source of truth the legality engine reads.

    `payload` holds the full rule-DSL JSON (validated by Pydantic before insert).
    Frequently filtered fields are denormalized into columns.
    """

    __tablename__ = "parking_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    curb_segment_id: Mapped[str] = mapped_column(
        ForeignKey("curb_segments.id"), index=True
    )
    sign_id: Mapped[str | None] = mapped_column(
        ForeignKey("parking_signs.id"), nullable=True
    )
    rule_type: Mapped[str] = mapped_column(String(30), index=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSON)  # full rule DSL object
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    curb_segment: Mapped[CurbSegment] = relationship(back_populates="rules")
    sign: Mapped[ParkingSign | None] = relationship(back_populates="rules")
