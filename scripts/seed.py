from datetime import datetime, timedelta, timezone

from app.database import Base, SessionLocal, engine
from app.models import Category, ReviewHistory

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Category).first():
            print("Database already has data; skipping seed.")
            return

        categories = [
            Category(name="Routing", description="Navigation and directions"),
            Category(name="Billing", description="Invoices and payments"),
            Category(name="Support", description="Customer help desk"),
        ]
        db.add_all(categories)
        db.flush()

        samples = [
            ("r-1", "Routing", 4, 0, "Got lost twice today", None, None),
            ("r-1", "Routing", 9, 5, "Fixed in the new update, love it!", None, None),
            ("r-2", "Routing", 10, 6, "Excellent directions", "enthusiastic", "positive"),
            ("r-3", "Billing", 2, 7, "Charged twice, awful experience", None, None),
            ("r-4", "Billing", 6, 8, "Invoice format is okay", "neutral", "neutral"),
            ("r-5", "Support", 7, 9, "Helpful agent", None, None),
            ("r-6", "Support", 3, 10, "No reply for days", "frustrated", "negative"),
        ]
        by_name = {c.name: c.id for c in categories}
        for review_id, cat, stars, hours, text, tone, sentiment in samples:
            ts = BASE + timedelta(hours=hours)
            db.add(
                ReviewHistory(
                    review_id=review_id,
                    category_id=by_name[cat],
                    stars=stars,
                    text=text,
                    tone=tone,
                    sentiment=sentiment,
                    created_at=ts,
                    updated_at=ts,
                )
            )
        db.commit()
        print("Seeded 3 categories and 7 review history rows.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
