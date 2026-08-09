"""images, including the upload-scoped deduplication key

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "images",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("bucket", sa.String(length=63), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("thumbnail_key", sa.String(length=512), nullable=True),
        sa.Column(
            "scope",
            sa.Enum("train", "evaluation", "upload", name="imagescope"),
            nullable=False,
        ),
        sa.Column("car_model_id", sa.SmallInteger(), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("ingested_at", mysql.DATETIME(fsp=6), server_default=sa.func.now(6), nullable=False),
        sa.Column("last_submitted_at", mysql.DATETIME(fsp=6), nullable=True),
        # Deduplication applies to UPLOADS ONLY (FR-025). The dataset may hold
        # byte-identical files under different classes, so a plain unique index on
        # content_sha256 would break migration. MySQL has no partial index, so the
        # key is a generated column that is NULL outside upload scope -- and MySQL
        # unique indexes ignore NULLs.
        sa.Column(
            "upload_dedup_key",
            sa.String(length=64),
            sa.Computed("(IF(scope = 'upload', content_sha256, NULL))", persisted=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["car_model_id"], ["car_models.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key", name="uq_images_object_key"),
        sa.UniqueConstraint("thumbnail_key", name="uq_images_thumbnail_key"),
        sa.UniqueConstraint("upload_dedup_key", name="uq_images_upload_dedup"),
    )
    op.create_index("ix_images_scope_ingested", "images", ["scope", "ingested_at"])
    op.create_index("ix_images_class_scope", "images", ["car_model_id", "scope", "id"])
    op.create_index("ix_images_sha", "images", ["content_sha256"])


def downgrade() -> None:
    op.drop_index("ix_images_sha", table_name="images")
    op.drop_index("ix_images_class_scope", table_name="images")
    op.drop_index("ix_images_scope_ingested", table_name="images")
    op.drop_table("images")
