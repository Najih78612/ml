"""car_models, model_versions, model_version_classes

Revision ID: 0001
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "car_models",
        sa.Column("id", sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_car_models_name"),
    )

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("identifier", sa.String(length=120), nullable=False),
        sa.Column("artifact_path", sa.String(length=512), nullable=False),
        sa.Column("input_width", sa.SmallInteger(), nullable=False),
        sa.Column("input_height", sa.SmallInteger(), nullable=False),
        sa.Column("validation_accuracy", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identifier", name="uq_model_versions_identifier"),
    )

    # Positional output-index -> car label map. The position column is what makes a
    # model output index resolvable to a name; a wrong order mislabels silently.
    op.create_table(
        "model_version_classes",
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("car_model_id", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["model_version_id"], ["model_versions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["car_model_id"], ["car_models.id"]),
        sa.PrimaryKeyConstraint("model_version_id", "position"),
        sa.UniqueConstraint("model_version_id", "car_model_id", name="uq_mvc_model_car"),
    )


def downgrade() -> None:
    op.drop_table("model_version_classes")
    op.drop_table("model_versions")
    op.drop_table("car_models")
