import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import CurbSegment, ParkingSign
from ..schemas.curbs import SignOut
from ..services.tasks import dispatch_sign_extraction
from .deps import get_segment_or_404

router = APIRouter(tags=["signs"])
settings = get_settings()

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post(
    "/curbs/{segment_id}/signs/upload",
    response_model=SignOut,
    status_code=202,
    summary="Upload a parking sign photo; rule extraction runs asynchronously",
)
async def upload_sign(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    hint: str | None = Form(default=None, description="Optional context hint for the extractor"),
    segment: CurbSegment = Depends(get_segment_or_404),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, f"Unsupported image type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image exceeds 10 MB limit")

    sign_id = f"sign-{uuid.uuid4().hex[:10]}"
    ext = Path(file.filename or "sign.jpg").suffix or ".jpg"
    uploads_dir = Path(settings.media_dir) / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / f"{sign_id}{ext}"
    dest.write_bytes(data)

    sign = ParkingSign(
        id=sign_id,
        curb_segment_id=segment.id,
        image_url=f"/media/uploads/{sign_id}{ext}",
        status="PENDING",
    )
    db.add(sign)
    db.commit()

    # Use the filename as an extraction hint too (drives the mock extractor)
    combined_hint = " ".join(filter(None, [hint, file.filename]))
    dispatch_sign_extraction(
        background_tasks, sign_id, str(dest), file.content_type, combined_hint or None
    )
    db.refresh(sign)
    return SignOut.model_validate(sign, from_attributes=True)


def _get_sign_or_404(sign_id: str, db: Session) -> ParkingSign:
    sign = db.get(ParkingSign, sign_id)
    if sign is None:
        raise HTTPException(404, f"Sign {sign_id} not found")
    return sign


@router.get("/signs/{sign_id}", response_model=SignOut, summary="Poll sign extraction status")
def get_sign(sign_id: str, db: Session = Depends(get_db)):
    return SignOut.model_validate(_get_sign_or_404(sign_id, db), from_attributes=True)


@router.post(
    "/signs/{sign_id}/approve",
    response_model=SignOut,
    summary="Approve reviewed extraction: materialize its rules into the legality engine",
)
def approve_sign(sign_id: str, db: Session = Depends(get_db)):
    from ..models import ParkingRule
    from ..schemas.rules import ParkingRuleDSL

    sign = _get_sign_or_404(sign_id, db)
    if sign.status != "EXTRACTED":
        raise HTTPException(409, f"Sign is {sign.status}; only EXTRACTED signs can be approved")
    if not sign.extracted_rules_json:
        raise HTTPException(422, "Sign has no extracted rules to approve")

    for payload in sign.extracted_rules_json:
        rule = ParkingRuleDSL.model_validate(payload)  # re-validate at the boundary
        db.add(
            ParkingRule(
                curb_segment_id=sign.curb_segment_id,
                sign_id=sign.id,
                rule_type=rule.type.value,
                priority=rule.priority or 0,
                payload=rule.model_dump(mode="json"),
            )
        )
    sign.status = "APPROVED"
    db.commit()
    db.refresh(sign)
    return SignOut.model_validate(sign, from_attributes=True)


@router.post(
    "/signs/{sign_id}/reject",
    response_model=SignOut,
    summary="Reject an extraction: its rules never reach the legality engine",
)
def reject_sign(sign_id: str, db: Session = Depends(get_db)):
    sign = _get_sign_or_404(sign_id, db)
    if sign.status not in ("EXTRACTED", "NEEDS_REVIEW"):
        raise HTTPException(409, f"Sign is {sign.status}; nothing to reject")
    sign.status = "REJECTED"
    db.commit()
    db.refresh(sign)
    return SignOut.model_validate(sign, from_attributes=True)
