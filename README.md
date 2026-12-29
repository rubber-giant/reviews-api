# reviews-api

FastAPI + SQLAlchemy/Alembic + Celery (Redis) for the review trends and listing API.

## Prerequisites

- Python 3.10+, pip
- Docker with Compose
- Run all commands from the repo root

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d
alembic upgrade head
python scripts/seed.py        # optional sample data
python scripts/run.py
```

`scripts/run.py` prompts for `OPENAI_API_KEY`, saves it to `.env`, and starts uvicorn + the Celery worker. Docs: `http://localhost:8000/docs`.

## API

- `GET /reviews/trends` — top 5 categories by descending average stars over the latest `ReviewHistory` row per `review_id`. Returns `id`, `name`, `description`, `average_stars`, `total_reviews`.
- `GET /reviews/?category_id=<id>` — 15 latest-version reviews per page, ordered by `created_at DESC, id DESC`; pass `?cursor=<next_cursor>` for the next page. Returns `id`, `text`, `stars`, `review_id`, `created_at`, `tone`, `sentiment`, `category_id`. Null `tone`/`sentiment` are filled by OpenAI from text + stars and saved back. Missing `OPENAI_API_KEY` returns 503; OpenAI errors return 502.
- Both endpoints enqueue `log_access.delay(...)` via Celery/Redis and respond immediately; the worker writes the access string to `access_log`.

```bash
curl "http://localhost:8000/reviews/?category_id=1"
```

## Indexes

- `(category_id, created_at DESC, id DESC)` — matches the listing filter, sort, and keyset predicate; paired with a correlated `NOT (EXISTS ...)` newer-version check, it is intended to let Postgres read in order and stop after the first page. Confirm with `EXPLAIN` on your data.
- `(review_id, created_at DESC, id DESC)` — supports the newer-version lookup and latest-version selection for trends.

## Tests

```bash
pytest -q
```
