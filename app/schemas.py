import base64
import json
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field


class TrendOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    average_stars: float
    total_reviews: int


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str | None
    stars: int = Field(ge=1, le=10)
    review_id: str
    created_at: datetime
    tone: str | None
    sentiment: str | None
    category_id: int


class ReviewPage(BaseModel):
    items: list[ReviewOut]
    next_cursor: str | None
    has_more: bool
    page_size: int


def encode_cursor(created_at: datetime, row_id: int) -> str:
    payload = {"created_at": created_at.isoformat(), "id": row_id}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        created_at = datetime.fromisoformat(payload["created_at"])
        row_id = int(payload["id"])
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return created_at.astimezone(timezone.utc), row_id
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid cursor") from exc
