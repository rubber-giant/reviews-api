from datetime import datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import Category, ReviewHistory


def latest_reviews_alias() -> aliased:
    """Alias holding only the newest ReviewHistory row per review_id."""
    ranked = select(
        ReviewHistory,
        func.row_number()
        .over(
            partition_by=ReviewHistory.review_id,
            order_by=(ReviewHistory.created_at.desc(), ReviewHistory.id.desc()),
        )
        .label("rn"),
    ).subquery()
    latest = select(ranked).where(ranked.c.rn == 1).subquery()
    return aliased(ReviewHistory, latest)


def get_trends(db: Session, limit: int = 5) -> list[dict]:
    latest = latest_reviews_alias()
    stmt = (
        select(
            Category.id,
            Category.name,
            Category.description,
            func.avg(latest.stars).label("average_stars"),
            func.count(latest.id).label("total_reviews"),
        )
        .join(latest, latest.category_id == Category.id)
        .group_by(Category.id, Category.name, Category.description)
        .order_by(func.avg(latest.stars).desc(), Category.id.asc())
        .limit(limit)
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "average_stars": round(float(row.average_stars), 2),
            "total_reviews": int(row.total_reviews),
        }
        for row in db.execute(stmt).all()
    ]


def reviews_query(
    category_id: int,
    page_size: int,
    cursor: tuple[datetime, int] | None = None,
) -> Select[tuple[ReviewHistory]]:
    latest = latest_reviews_alias()
    stmt = select(latest).where(latest.category_id == category_id)
    if cursor is not None:
        created_at, row_id = cursor
        stmt = stmt.where(
            or_(
                latest.created_at < created_at,
                (latest.created_at == created_at) & (latest.id < row_id),
            )
        )
    return stmt.order_by(latest.created_at.desc(), latest.id.desc()).limit(
        page_size + 1
    )
