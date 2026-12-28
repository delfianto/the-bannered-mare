"""version embeddings and track indexing state

Revision ID: c3e4f5a6b7d8
Revises: b2d3e4f5a6c7
Create Date: 2026-12-28 23:15:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c3e4f5a6b7d8"
down_revision = "b2d3e4f5a6c7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "content_revision",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="Monotonic counter incremented whenever visible message content changes",
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "embedding_status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
            comment="Indexing status: pending, indexed, failed",
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "embedding_error",
            sa.Text(),
            nullable=True,
            comment="Last indexing failure message for retry diagnostics",
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "embedding_config_key",
            sa.String(length=160),
            nullable=True,
            comment="Embedding configuration key of the currently indexed revision",
        ),
    )

    op.add_column(
        "data_bank_entries",
        sa.Column(
            "content_revision",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="Monotonic counter incremented when entry content changes",
        ),
    )
    op.add_column(
        "data_bank_entries",
        sa.Column(
            "embedding_status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
            comment="Indexing status: pending, indexed, failed",
        ),
    )
    op.add_column(
        "data_bank_entries",
        sa.Column(
            "embedding_error",
            sa.Text(),
            nullable=True,
            comment="Last indexing failure message for retry diagnostics",
        ),
    )
    op.add_column(
        "data_bank_entries",
        sa.Column(
            "embedding_config_key",
            sa.String(length=160),
            nullable=True,
            comment="Embedding configuration key of the currently indexed revision",
        ),
    )

    op.add_column(
        "embeddings",
        sa.Column(
            "source_revision",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="Source content_revision that produced this vector",
        ),
    )
    op.add_column(
        "embeddings",
        sa.Column(
            "embedding_config_key",
            sa.String(length=160),
            server_default="",
            nullable=False,
            comment="Provider/model/dimension configuration key for compatibility filtering",
        ),
    )
    op.create_index(
        "ix_embeddings_source_config",
        "embeddings",
        ["source_type", "source_id", "embedding_config_key", "source_revision"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_embeddings_source_config", table_name="embeddings")
    op.drop_column("embeddings", "embedding_config_key")
    op.drop_column("embeddings", "source_revision")

    op.drop_column("data_bank_entries", "embedding_config_key")
    op.drop_column("data_bank_entries", "embedding_error")
    op.drop_column("data_bank_entries", "embedding_status")
    op.drop_column("data_bank_entries", "content_revision")

    op.drop_column("messages", "embedding_config_key")
    op.drop_column("messages", "embedding_error")
    op.drop_column("messages", "embedding_status")
    op.drop_column("messages", "content_revision")
