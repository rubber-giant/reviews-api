import json
import logging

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


def _heuristic(text: str | None, stars: int) -> tuple[str, str]:
    body = (text or "").lower()
    negative_words = ("awful", "terrible", "worst", "broken", "hate", "useless", "bad")
    positive_words = ("love", "excellent", "amazing", "great", "best", "perfect")

    if any(word in body for word in negative_words):
        sentiment = "negative"
    elif any(word in body for word in positive_words):
        sentiment = "positive"
    elif stars >= 7:
        sentiment = "positive"
    elif stars <= 4:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    if sentiment == "positive":
        tone = "enthusiastic" if stars >= 9 else "appreciative"
    elif sentiment == "negative":
        tone = "frustrated" if stars <= 3 else "critical"
    else:
        tone = "neutral"
    return tone, sentiment


def _from_openai(text: str | None, stars: int) -> tuple[str, str] | None:
    from openai import OpenAI

    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)
    response = client.chat.completions.create(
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
    data = json.loads(response.choices[0].message.content or "{}")
    tone, sentiment = str(data.get("tone", "")), str(data.get("sentiment", ""))
    if tone in TONES and sentiment in SENTIMENTS:
        return tone, sentiment
    return None


def infer_tone_sentiment(text: str | None, stars: int) -> tuple[str, str]:
    settings = get_settings()
    if settings.openai_api_key:
        try:
            result = _from_openai(text, stars)
            if result is not None:
                return result
        except Exception:
            logger.exception("LLM classification failed; using heuristic fallback")
    return _heuristic(text, stars)
