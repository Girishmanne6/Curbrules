from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..config import get_settings
from ..services.extraction import get_extractor
from ..services.extraction.base import ExtractionError, ExtractionResult

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post(
    "/extract-sign-rules",
    response_model=ExtractionResult,
    summary="Stateless AI extraction: sign photo in, structured rule DSL out",
    description=(
        "Converts a parking sign photo into validated rule-DSL objects. "
        "This endpoint never decides legality; that is the deterministic "
        "legality engine's job."
    ),
)
async def extract_sign_rules(
    file: UploadFile = File(...),
    hint: str | None = Form(default=None),
):
    data = await file.read()
    try:
        result = get_extractor().extract(data, file.content_type or "image/jpeg", hint)
    except ExtractionError as exc:
        raise HTTPException(422, str(exc))
    return result


@router.get("/provider", summary="Which extraction provider is active")
def provider():
    settings = get_settings()
    return {
        "provider": settings.resolved_ai_provider,
        "model": settings.openai_model if settings.resolved_ai_provider == "openai" else "mock-extractor-v1",
        "openai_key_configured": bool(settings.openai_api_key),
    }
