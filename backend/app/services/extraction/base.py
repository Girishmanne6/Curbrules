"""AI extraction boundary.

The contract: an extractor takes a sign photo and returns ``ExtractionResult``
containing rule-DSL objects. It never decides legality — that is the
deterministic engine's job. Implementations are swappable (OpenAI vision in
production, a mock for tests/offline demos) behind ``SignRuleExtractor``.
"""
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field, ValidationError

from ...schemas.rules import ParkingRuleDSL


class ExtractionResult(BaseModel):
    raw_text: str = Field(description="Verbatim text read off the sign")
    rules: list[ParkingRuleDSL] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    model: str = "unknown"


class ExtractionError(Exception):
    """Raised when the AI output cannot be validated into the rule DSL."""


@runtime_checkable
class SignRuleExtractor(Protocol):
    name: str

    def extract(self, image_bytes: bytes, content_type: str, hint: str | None = None) -> ExtractionResult:
        """Convert a sign photo into structured rules. Must raise
        ExtractionError on unrecoverable failures."""
        ...


def validate_extraction_payload(payload: Any) -> ExtractionResult:
    """Strictly validate a raw (possibly malformed) AI JSON payload.

    Malformed rules are rejected loudly rather than silently coerced; the
    caller marks the sign NEEDS_REVIEW so a human can intervene.
    """
    if not isinstance(payload, dict):
        raise ExtractionError(f"Extraction payload must be an object, got {type(payload).__name__}")
    try:
        return ExtractionResult.model_validate(payload)
    except ValidationError as exc:
        raise ExtractionError(f"Invalid extraction payload: {exc}") from exc
