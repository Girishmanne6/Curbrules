"""Sign extraction job.

Dispatch strategy: if REDIS_URL is configured the job is enqueued on an RQ
worker (docker compose); otherwise it runs as a FastAPI background task.
Either way the job body is identical and owns its own DB session.
"""
from pathlib import Path

from ..config import get_settings
from ..db import SessionLocal
from ..models import ParkingSign
from .extraction import get_extractor
from .extraction.base import ExtractionError

settings = get_settings()


def run_sign_extraction(sign_id: str, image_path: str, content_type: str, hint: str | None) -> None:
    db = SessionLocal()
    try:
        sign = db.get(ParkingSign, sign_id)
        if sign is None:
            return
        sign.status = "EXTRACTING"
        db.commit()

        try:
            extractor = get_extractor()
            result = extractor.extract(Path(image_path).read_bytes(), content_type, hint)
        except ExtractionError as exc:
            sign.status = "NEEDS_REVIEW"
            sign.error = str(exc)
            db.commit()
            return
        except Exception as exc:  # unexpected failure
            sign.status = "FAILED"
            sign.error = str(exc)
            db.commit()
            return

        # Human-in-the-loop boundary: extracted rules are stored on the sign
        # for review, but are NOT materialized into parking_rules until a
        # human approves them (POST /signs/{id}/approve).
        sign.raw_text = result.raw_text
        sign.extracted_rules_json = [r.model_dump(mode="json") for r in result.rules]
        sign.confidence = result.confidence
        sign.status = "EXTRACTED"
        sign.error = None
        db.commit()
    finally:
        db.close()


def dispatch_sign_extraction(background_tasks, sign_id: str, image_path: str, content_type: str, hint: str | None) -> str:
    """Returns the execution mode used ("rq" or "inline")."""
    if settings.redis_url:
        try:
            from redis import Redis
            from rq import Queue

            queue = Queue("extraction", connection=Redis.from_url(settings.redis_url))
            queue.enqueue(run_sign_extraction, sign_id, image_path, content_type, hint)
            return "rq"
        except Exception:
            pass  # fall back to inline if redis is unreachable
    background_tasks.add_task(run_sign_extraction, sign_id, image_path, content_type, hint)
    return "inline"
