from datetime import datetime

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement

from app.models import Category, ReviewHistory


def is_latest(row: aliased) -> ColumnElement[bool]:
    # True when no newer version exists for the same review_id.
    newer = aliased(ReviewHistory)
    return ~exists(
        select(1).where(
            newer.review_id == row.review_id,
            or_(
                newer.created_at > row.created_at,
                (newer.created_at == row.created_at) & (newer.id > row.id),
            ),
        )
    )


def get_trends(db: Session, limit: int = 5) -> list[dict]:
    latest = aliased(ReviewHistory)
    stmt = (
        select(
            Category.id,
            Category.name,
            Category.description,
            func.avg(latest.stars).label("average_stars"),
            func.count(latest.id).label("total_reviews"),
        )
        .join(latest, latest.category_id == Category.id)
        .where(is_latest(latest))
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
    row = aliased(ReviewHistory)
    stmt = select(row).where(row.category_id == category_id, is_latest(row))
    if cursor is not None:
        created_at, row_id = cursor
        stmt = stmt.where(
            or_(
                row.created_at < created_at,
                (row.created_at == created_at) & (row.id < row_id),
            )
        )
    return stmt.order_by(row.created_at.desc(), row.id.desc()).limit(page_size + 1)
