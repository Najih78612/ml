"""predictions, with the mutually-exclusive outcome constraint

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# A succeeded row must carry a class and confidence; a failed row must carry a
# reason and neither of the other two. Enforced in the database so a failed
# attempt can never masquerade as a prediction with a NULL class (FR-023).
OUTCOME_CHECK = (
    "("
    "  outcome = 'succeeded'"
    "  AND predicted_car_model_id IS NOT NULL"
    "  AND confidence IS NOT NULL"
    "  AND failure_reason IS NULL"
    ") OR ("
    "  outcome = 'failed'"
    "  AND predicted_car_model_id IS NULL"
    "  AND confidence IS NULL"
    "  AND failure_reason IS NOT NULL"
    ")"
)


def upgrade() -> None:
    op.create_table(
        "predictions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("image_id", sa.BigInteger(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum("succeeded", "failed", name="predictionoutcome"),
            nullable=False,
        ),
        sa.Column("predicted_car_model_id", sa.SmallInteger(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=6, scale=5), nullable=True),
        sa.Column("ranked_results", sa.JSON(), nullable=True),
        sa.Column("failure_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.ForeignKeyConstraint(["image_id"], ["images.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"]),
        sa.ForeignKeyConstraint(["predicted_car_model_id"], ["car_models.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(OUTCOME_CHECK, name="ck_predictions_outcome"),
    )
    op.create_index("ix_predictions_created", "predictions", ["created_at"])
    op.create_index("ix_predictions_outcome", "predictions", ["outcome"])
    op.create_index("ix_predictions_predicted", "predictions", ["predicted_car_model_id"])


def downgrade() -> None:
    op.drop_index("ix_predictions_predicted", table_name="predictions")
    op.drop_index("ix_predictions_outcome", table_name="predictions")
    op.drop_index("ix_predictions_created", table_name="predictions")
    op.drop_table("predictions")
