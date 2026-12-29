# Reviews Backend Assignment

FastAPI + SQLAlchemy/Alembic + Celery (Redis) implementation of the review trends and review listing API.

## Layout

- `app/models.py` — `Category`, `ReviewHistory`, `AccessLog` (`stars` constrained to 1..10)
- `app/crud.py` — latest version per `review_id` via a correlated `NOT EXISTS` anti-join, trends aggregation, keyset query
- `app/main.py` — `GET /reviews/trends` and `GET /reviews/?category_id=...`
- `app/llm.py` — OpenAI tone/sentiment inference; fails loudly on missing config or invalid responses
- `app/celery_app.py`, `app/tasks.py` — Redis-backed Celery app and fire-and-forget access logger
- `alembic/` — initial schema migration
- `scripts/run.py` — prompts for `OPENAI_API_KEY`, writes `.env`, starts API + worker
- `tests/` — API, pagination, LLM enrichment, task, and launcher tests

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

docker compose up -d          # Postgres + Redis
alembic upgrade head
python scripts/seed.py        # optional sample data
python scripts/run.py         # prompts for OpenAI key, saves .env, starts API + worker
```

`scripts/run.py` creates `.env` from `.env.example` if needed, asks for `OPENAI_API_KEY` (hidden input) when it is blank, saves it directly to `.env`, and launches both uvicorn and the Celery worker. On later runs it reuses the saved key without prompting.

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

Pass `next_cursor` as `?cursor=...` for the next page. If a returned row has a null `tone` or `sentiment`, OpenAI (`OPENAI_MODEL`, default `gpt-4o-mini`) classifies it from the text and stars, and the result is saved back to that row. `OPENAI_API_KEY` is required: without it the endpoint returns `503` with a clear detail message, and OpenAI failures or invalid JSON/enums return `502` (no silent heuristic fallback).

Both endpoints enqueue `log_access.delay(...)` and return immediately; the Celery worker writes `GET /reviews/trends` or `GET /reviews/?category_id=<category_id>` to `access_log`.

## Indexing and scale

`review_history` has two composite indexes:

- `ix_review_history_category_created (category_id, created_at DESC, id DESC)` — the listing query filters by `category_id`, applies the keyset predicate, and includes the newest version via a correlated `NOT (EXISTS ...)` check against the second index. Because rows arrive in the exact `ORDER BY created_at DESC, id DESC` order, Postgres can stream the first `LIMIT 16` rows and stop: no full-table scan and no sort.
- `ix_review_history_latest_by_review (review_id, created_at DESC, id DESC)` — supports the "is there a newer version?" anti-join lookup in O(log n) per row, and the global latest-version selection used by `/reviews/trends`.

Trends aggregates over the latest version of every review across all categories by definition, so it scans the table using the `review_id` index; listing is bounded by the requested category and page size.

## Tests

```bash
pytest -q
```
