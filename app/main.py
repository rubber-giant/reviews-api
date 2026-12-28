import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crud import get_trends, reviews_query
from app.database import get_db
from app.llm import LLMConfigurationError, LLMInferenceError, infer_tone_sentiment
from app.models import ReviewHistory
from app.schemas import ReviewOut, ReviewPage, TrendOut, decode_cursor, encode_cursor
from app.tasks import log_access

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not get_settings().openai_api_key:
        logger.error(
            "OPENAI_API_KEY is not set; /reviews/ returns 503 when tone or sentiment is null"
        )
    yield


app = FastAPI(title="Reviews API", lifespan=lifespan)


def dispatch_access_log(message: str) -> None:
    # Fire-and-forget: never block the response on Redis or the worker.
    try:
        log_access.delay(message)
    except Exception as exc:
        logger.warning("Could not enqueue access log %r: %s", message, exc)


@app.get("/reviews/trends", response_model=list[TrendOut])
def get_review_trends(db: Session = Depends(get_db)) -> list[dict]:
    result = get_trends(db)
    dispatch_access_log("GET /reviews/trends")
    return result


@app.get("/reviews/", response_model=ReviewPage)
def get_reviews(
    category_id: int = Query(..., gt=0),
    cursor: str | None = None,
    db: Session = Depends(get_db),
) -> ReviewPage:
    decoded = None
    if cursor:
        try:
            decoded = decode_cursor(cursor)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid cursor") from None

    page_size = get_settings().page_size
    rows = db.scalars(reviews_query(category_id, page_size, decoded)).all()
    has_more = len(rows) > page_size
    page = rows[:page_size]

    enriched = False
    for row in page:
        if row.tone is None or row.sentiment is None:
            try:
                tone, sentiment = infer_tone_sentiment(row.text, row.stars)
            except LLMConfigurationError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except LLMInferenceError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            row.tone = row.tone or tone
            row.sentiment = row.sentiment or sentiment
            db.execute(
                update(ReviewHistory)
                .where(
                    or_(
                        ReviewHistory.tone.is_(None),
                        ReviewHistory.sentiment.is_(None),
                    )
                )
                .where(ReviewHistory.id == row.id)
                .values(tone=row.tone, sentiment=row.sentiment)
            )
            enriched = True
    if enriched:
        db.commit()

    dispatch_access_log(f"GET /reviews/?category_id={category_id}")
    return ReviewPage(
        items=[ReviewOut.model_validate(row) for row in page],
        next_cursor=(
            encode_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        ),
        has_more=has_more,
        page_size=page_size,
    )
