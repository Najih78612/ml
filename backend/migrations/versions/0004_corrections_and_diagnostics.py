"""corrections and diagnostic_records

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "corrections",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("prediction_id", sa.BigInteger(), nullable=False),
        sa.Column("correct_car_model_id", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.func.now(6),
            server_onupdate=sa.func.now(6),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["correct_car_model_id"], ["car_models.id"]),
        sa.PrimaryKeyConstraint("id"),
        # At most one correction per prediction; re-submitting updates it.
        sa.UniqueConstraint("prediction_id", name="uq_corrections_prediction"),
    )

    op.create_table(
        "diagnostic_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("occurred_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.Column("operation", sa.String(length=100), nullable=False),
        sa.Column("failure_category", sa.String(length=100), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_diagnostics_occurred", "diagnostic_records", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_diagnostics_occurred", table_name="diagnostic_records")
    op.drop_table("diagnostic_records")
    op.drop_table("corrections")
