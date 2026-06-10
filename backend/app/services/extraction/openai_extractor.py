"""OpenAI vision-based sign rule extractor.

Reads OPENAI_API_KEY from the environment (.env) — never hardcoded.
The model is instructed to transcribe and structure the sign only; it is
explicitly told NOT to judge legality. Output is strictly validated against
the rule DSL before it is ever persisted.
"""
import base64
import json

from ...config import get_settings
from .base import ExtractionError, ExtractionResult, validate_extraction_payload

SYSTEM_PROMPT = """\
You convert photos of US street parking signs into structured JSON rules.
You DO NOT decide whether parking is legal. You only transcribe and structure
what the sign says.

Return a single JSON object:
{
  "raw_text": "<verbatim text of the sign(s)>",
  "confidence": <0.0-1.0 overall reading confidence>,
  "rules": [
    {
      "type": "NO_PARKING" | "STREET_CLEANING" | "METERED" | "PERMIT_ONLY" | "LOADING_ZONE" | "MAX_DURATION" | "FREE_PARKING",
      "days": ["MON","TUE","WED","THU","FRI","SAT","SUN"] or null for every day,
      "start_time": "HH:MM" 24h or null for all day,
      "end_time": "HH:MM" 24h or null,
      "effective_start_date": "YYYY-MM-DD" or null,
      "effective_end_date": "YYYY-MM-DD" or null,
      "exceptions": ["CITY_HOLIDAY", "SUNDAY"] (include CITY_HOLIDAY if the sign says 'except holidays'),
      "max_duration_minutes": integer or null (set for time limits like '2 HOUR PARKING'),
      "permit_zone": "<zone letter>" or null (for residential permit areas),
      "source": "SIGN_PHOTO",
      "confidence": <0.0-1.0 confidence for this rule>
    }
  ]
}

Rules of thumb:
- 'STREET CLEANING' signs => STREET_CLEANING.
- 'TOW-AWAY NO STOPPING/NO PARKING' => NO_PARKING.
- Residential permit signs ('EXCEPT VEHICLES WITH PERMIT AREA X') => PERMIT_ONLY
  with permit_zone and max_duration_minutes for the visitor limit.
- Meter/pay station signs => METERED.
- Yellow/white commercial loading => LOADING_ZONE.
- A bare time limit ('2 HOUR PARKING 9AM-6PM') with no meter => MAX_DURATION.
- start_time and end_time must both be set or both be null.
- If a window crosses midnight (e.g. 10PM-6AM) keep start_time=22:00, end_time=06:00.
Return ONLY the JSON object.
"""


class OpenAISignRuleExtractor:
    name = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise ExtractionError(
                "OPENAI_API_KEY is not configured; set it in .env or use the mock extractor."
            )
        from openai import OpenAI

        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_model

    def extract(
        self, image_bytes: bytes, content_type: str, hint: str | None = None
    ) -> ExtractionResult:
        b64 = base64.b64encode(image_bytes).decode()
        user_content = [
            {
                "type": "text",
                "text": "Extract structured parking rules from this sign photo."
                + (f" Context hint: {hint}" if hint else ""),
            },
            {
                "type": "image_url",
                "image_url": {"url": f"data:{content_type};base64,{b64}"},
            },
        ]
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
            )
            payload = json.loads(response.choices[0].message.content or "{}")
        except ExtractionError:
            raise
        except Exception as exc:  # network/SDK errors -> uniform boundary error
            raise ExtractionError(f"OpenAI extraction failed: {exc}") from exc

        result = validate_extraction_payload(payload)
        result.model = self._model
        return result
