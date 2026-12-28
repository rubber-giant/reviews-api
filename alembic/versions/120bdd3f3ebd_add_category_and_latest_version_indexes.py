"""add category and latest-version indexes

Revision ID: 120bdd3f3ebd
Revises: 5f2215597d71
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "120bdd3f3ebd"
down_revision: str | None = "5f2215597d71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_review_history_review_latest", table_name="review_history")
    op.create_index(
        "ix_review_history_latest_by_review",
        "review_history",
        ["review_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_review_history_category_created",
        "review_history",
        ["category_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_review_history_category_created", table_name="review_history")
    op.drop_index("ix_review_history_latest_by_review", table_name="review_history")
    op.create_index(
        "ix_review_history_review_latest",
        "review_history",
        ["review_id", "created_at", "id"],
    )
