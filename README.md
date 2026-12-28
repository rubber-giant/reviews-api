# Reviews Backend Assignment

FastAPI + SQLAlchemy/Alembic + Celery (Redis) implementation of the review trends and review listing API.

## Layout

- `app/models.py` — `Category`, `ReviewHistory`, `AccessLog` (`stars` constrained to 1..10)
- `app/crud.py` — latest version per `review_id` via `row_number()` window function, trends aggregation, keyset query
- `app/main.py` — `GET /reviews/trends` and `GET /reviews/?category_id=...`
- `app/llm.py` — tone/sentiment inference (OpenAI, with a deterministic fallback when no API key is set)
- `app/celery_app.py`, `app/tasks.py` — Redis-backed Celery app and fire-and-forget access logger
- `alembic/` — initial schema migration
- `tests/test_api.py` — API, pagination, LLM enrichment, and task tests

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

docker compose up -d          # Postgres + Redis
alembic upgrade head
python scripts/seed.py        # optional sample data

celery -A app.celery_app:celery_app worker --loglevel=info
uvicorn app.main:app --reload
```

API docs: `http://localhost:8000/docs`

## Endpoints

`GET /reviews/trends` returns the top 5 categories ordered by descending average stars, computed over the latest `ReviewHistory` row of each `review_id`:

```json
[
  {"id": 1, "name": "Routing", "description": "Navigation and directions",
   "average_stars": 9.5, "total_reviews": 2}
]
```

`GET /reviews/?category_id=1` returns 15 latest-version reviews per page, ordered by `created_at` descending (ties broken by `id`), with an opaque base64 `next_cursor`:

```json
{
  "items": [{"id": 2, "text": "...", "stars": 9, "review_id": "r-1",
             "created_at": "2026-01-01T05:00:00Z", "tone": "enthusiastic",
             "sentiment": "positive", "category_id": 1}],
  "next_cursor": "...",
  "has_more": true,
  "page_size": 15
}
```

Pass `next_cursor` as `?cursor=...` for the next page. If a returned row has a null `tone` or `sentiment`, it is inferred from the text and stars, saved back to that row, and included in the response. Set `OPENAI_API_KEY` to use OpenAI (`OPENAI_MODEL`, default `gpt-4o-mini`); otherwise a keyword/star heuristic is used.

Both endpoints enqueue `log_access.delay(...)` and return immediately; the Celery worker writes `GET /reviews/trends` or `GET /reviews/?category_id=<category_id>` to `access_log`.

## Tests

```bash
pytest -q
```
