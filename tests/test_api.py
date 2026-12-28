import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.crud import reviews_query
from app.database import Base, SessionLocal, engine
from app.main import app, get_db
from app.models import AccessLog, Category, ReviewHistory
from app.tasks import log_access

BASE_TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def log_calls(monkeypatch):
    calls = []
    monkeypatch.setattr("app.main.log_access.delay", lambda message: calls.append(message))
    return calls


def add_categories(db, names):
    categories = [Category(name=name, description=f"{name} desc") for name in names]
    db.add_all(categories)
    db.flush()
    return {c.name: c.id for c in categories}


def add_review(db, review_id, category_id, stars, offset_hours, **kwargs):
    row = ReviewHistory(
        review_id=review_id,
        category_id=category_id,
        stars=stars,
        text=kwargs.get("text", f"Review {review_id}"),
        tone=kwargs.get("tone"),
        sentiment=kwargs.get("sentiment"),
        created_at=BASE_TIME + timedelta(hours=offset_hours),
        updated_at=BASE_TIME + timedelta(hours=offset_hours),
    )
    db.add(row)
    db.flush()
    return row


def test_trends_uses_latest_version_and_top_five(client, db, log_calls):
    cats = add_categories(db, ["a", "b", "c", "d", "e", "f"])
    for i, name in enumerate(["a", "b", "c", "d", "e", "f"]):
        add_review(db, f"r{i}", cats[name], stars=10 - i, offset_hours=i)
    # r0 moved to category "f" with a lower rating; older version must not count for "a".
    add_review(db, "r0", cats["f"], stars=2, offset_hours=20)

    response = client.get("/reviews/trends")
    assert response.status_code == 200
    data = response.json()

    assert len(data) == 5
    assert [item["name"] for item in data] == ["b", "c", "d", "e", "f"]
    assert data[0]["average_stars"] == 9.0
    assert data[0]["total_reviews"] == 1
    assert data[0]["description"] == "b desc"
    assert data[-1]["average_stars"] == 3.5
    assert data[-1]["total_reviews"] == 2
    assert log_calls == ["GET /reviews/trends"]


def test_trends_averages_multiple_reviews(client, db, log_calls):
    cats = add_categories(db, ["good", "bad"])
    add_review(db, "r1", cats["good"], stars=8, offset_hours=1)
    add_review(db, "r2", cats["good"], stars=10, offset_hours=2)
    add_review(db, "r3", cats["bad"], stars=3, offset_hours=3)

    data = client.get("/reviews/trends").json()
    assert data[0]["name"] == "good"
    assert data[0]["average_stars"] == 9.0
    assert data[0]["total_reviews"] == 2


def test_reviews_trailing_slash_has_no_redirect(client, db, log_calls):
    cats = add_categories(db, ["a"])
    add_review(db, "r1", cats["a"], stars=5, offset_hours=1,
               tone="neutral", sentiment="neutral")
    response = client.get(
        "/reviews/", params={"category_id": cats["a"]}, follow_redirects=False
    )
    assert response.status_code == 200


def test_reviews_cursor_pagination_and_ordering(client, db, log_calls):
    cats = add_categories(db, "ab")
    for i in range(20):
        add_review(
            db, f"r{i}", cats["a"], stars=5, offset_hours=i,
            tone="neutral", sentiment="neutral",
        )
    # Later edit of r0 is now the newest item in category "a".
    add_review(db, "r0", cats["a"], stars=1, offset_hours=100,
               tone="neutral", sentiment="neutral")
    add_review(db, "other", cats["b"], stars=9, offset_hours=100)

    first = client.get("/reviews/", params={"category_id": cats["a"]})
    assert first.status_code == 200
    page1 = first.json()
    assert page1["page_size"] == 15
    assert len(page1["items"]) == 15
    assert page1["has_more"] is True
    assert [item["review_id"] for item in page1["items"]] == ["r0"] + [
        f"r{i}" for i in range(19, 5, -1)
    ]
    assert set(page1["items"][0]) == {
        "id", "text", "stars", "review_id", "created_at",
        "tone", "sentiment", "category_id",
    }

    second = client.get(
        "/reviews/",
        params={"category_id": cats["a"], "cursor": page1["next_cursor"]},
    )
    assert second.status_code == 200
    page2 = second.json()
    assert len(page2["items"]) == 5
    assert page2["has_more"] is False
    assert page2["next_cursor"] is None
    assert [item["review_id"] for item in page2["items"]] == [
        f"r{i}" for i in range(5, 0, -1)
    ]
    assert log_calls == [
        f"GET /reviews/?category_id={cats['a']}",
        f"GET /reviews/?category_id={cats['a']}",
    ]


def test_created_at_ties_use_id_tiebreaker(client, db, log_calls):
    cats = add_categories(db, ["a"])
    ids = [
        add_review(db, f"r{i}", cats["a"], stars=5, offset_hours=1,
                   tone="neutral", sentiment="neutral").id
        for i in range(3)
    ]
    page = client.get("/reviews/", params={"category_id": cats["a"]}).json()
    assert [item["id"] for item in page["items"]] == sorted(ids, reverse=True)


def test_listing_query_uses_category_index_and_anti_join():
    sql = str(reviews_query(1, 15))
    assert "NOT (EXISTS" in sql
    assert "ORDER BY review_history_1.created_at DESC, review_history_1.id DESC" in sql
    assert "OVER (" not in sql


def test_llm_enriches_null_fields_and_persists(client, db, monkeypatch, log_calls):
    calls = []

    def fake_llm(text, stars):
        calls.append((text, stars))
        return "appreciative", "positive"

    monkeypatch.setattr("app.main.infer_tone_sentiment", fake_llm)
    cats = add_categories(db, ["a"])
    partial = add_review(db, "r1", cats["a"], stars=9, offset_hours=1, tone="existing")
    filled = add_review(db, "r2", cats["a"], stars=2, offset_hours=2,
                        tone="neutral", sentiment="neutral")
    assert filled.id

    data = client.get("/reviews/", params={"category_id": cats["a"]}).json()
    by_id = {item["id"]: item for item in data["items"]}
    assert by_id[partial.id]["tone"] == "existing"
    assert by_id[partial.id]["sentiment"] == "positive"
    assert len(calls) == 1
    assert calls[0][1] == 9

    saved = db.get(ReviewHistory, partial.id)
    assert saved.tone == "existing"
    assert saved.sentiment == "positive"

    client.get("/reviews/", params={"category_id": cats["a"]})
    assert len(calls) == 1


def test_llm_called_with_prompt_containing_text_and_stars(client, db, monkeypatch):
    prompts = []

    class FakeCompletions:
        def create(self, **kwargs):
            prompts.append(kwargs["messages"][1]["content"])
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(
                    content=json.dumps({"tone": "frustrated", "sentiment": "negative"})
                ))]
            )

    monkeypatch.setattr("app.llm.OpenAI", lambda api_key: SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    ))
    cats = add_categories(db, ["a"])
    row = add_review(db, "r1", cats["a"], stars=2, offset_hours=1, text="Awful app")

    data = client.get("/reviews/", params={"category_id": cats["a"]}).json()
    assert data["items"][0]["tone"] == "frustrated"
    assert data["items"][0]["sentiment"] == "negative"
    assert "Awful app" in prompts[0]
    assert "Stars: 2" in prompts[0]
    assert db.get(ReviewHistory, row.id).sentiment == "negative"


def test_missing_api_key_returns_503(client, db, monkeypatch, log_calls):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()
    cats = add_categories(db, ["a"])
    row = add_review(db, "r1", cats["a"], stars=5, offset_hours=1)

    response = client.get("/reviews/", params={"category_id": cats["a"]})
    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]
    assert db.get(ReviewHistory, row.id).tone is None
    get_settings.cache_clear()


def test_openai_failure_returns_502_without_fallback(client, db, monkeypatch, log_calls):
    def broken_openai(api_key):
        raise RuntimeError("bad key")

    monkeypatch.setattr("app.llm.OpenAI", broken_openai)
    cats = add_categories(db, ["a"])
    row = add_review(db, "r1", cats["a"], stars=9, offset_hours=1)

    response = client.get("/reviews/", params={"category_id": cats["a"]})
    assert response.status_code == 502
    assert "bad key" in response.json()["detail"]
    assert db.get(ReviewHistory, row.id).tone is None


def test_invalid_llm_values_return_502(client, db, monkeypatch, log_calls):
    monkeypatch.setattr("app.llm.OpenAI", lambda api_key: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"tone": "wild", "sentiment": "meh"}')
            )])
        ))
    ))
    cats = add_categories(db, ["a"])
    add_review(db, "r1", cats["a"], stars=5, offset_hours=1)

    response = client.get("/reviews/", params={"category_id": cats["a"]})
    assert response.status_code == 502


def test_invalid_cursor(client, db, log_calls):
    cats = add_categories(db, ["a"])
    add_review(db, "r1", cats["a"], stars=5, offset_hours=1)
    response = client.get(
        "/reviews/", params={"category_id": cats["a"], "cursor": "not-a-cursor"}
    )
    assert response.status_code == 400


def test_access_log_task_writes_row(db):
    log_access("GET /reviews/trends")
    rows = db.scalars(select(AccessLog)).all()
    assert [row.text for row in rows] == ["GET /reviews/trends"]


def test_stars_range_constraint(db):
    cats = add_categories(db, ["a"])
    with pytest.raises(Exception):
        add_review(db, "r1", cats["a"], stars=11, offset_hours=1)
        db.commit()
    db.rollback()
