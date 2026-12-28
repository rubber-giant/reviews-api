import json
import logging

from openai import OpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)

TONES = ("enthusiastic", "appreciative", "neutral", "critical", "frustrated")
SENTIMENTS = ("positive", "neutral", "negative")

PROMPT = """Classify the following customer review.
Return only a JSON object with two keys: "tone" and "sentiment".
"tone" must be one of: enthusiastic, appreciative, neutral, critical, frustrated.
"sentiment" must be one of: positive, neutral, negative.
Use both the text and the star rating (1-10) as signals; stars are authoritative when text is empty.

Stars: {stars}
Text: {text}"""


class LLMConfigurationError(RuntimeError):
    pass


class LLMInferenceError(RuntimeError):
    pass


def infer_tone_sentiment(text: str | None, stars: int) -> tuple[str, str]:
    settings = get_settings()
    if not settings.openai_api_key:
        raise LLMConfigurationError(
            "OPENAI_API_KEY is required to infer tone and sentiment"
        )

    try:
        response = OpenAI(api_key=settings.openai_api_key).chat.completions.create(
            model=settings.openai_model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "You classify reviews into tone and sentiment. Output JSON only.",
                },
                {"role": "user", "content": PROMPT.format(stars=stars, text=text or "")},
            ],
        )
    except Exception as exc:
        raise LLMInferenceError(f"OpenAI request failed: {exc}") from exc

    try:
        data = json.loads(response.choices[0].message.content or "{}")
        tone, sentiment = str(data["tone"]), str(data["sentiment"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMInferenceError(f"Invalid LLM response: {exc}") from exc

    if tone not in TONES or sentiment not in SENTIMENTS:
        raise LLMInferenceError(
            f"LLM returned unsupported tone={tone!r} sentiment={sentiment!r}"
        )
    return tone, sentiment
