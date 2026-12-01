"""Таблица снимков цен price_snapshots.

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "price_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_price_snapshots_ticker_collected_at",
        "price_snapshots",
        ["ticker", "collected_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_price_snapshots_ticker_collected_at", table_name="price_snapshots")
    op.drop_table("price_snapshots")
