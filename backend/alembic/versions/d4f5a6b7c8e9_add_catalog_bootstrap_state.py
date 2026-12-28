"""add catalog bootstrap state table

Revision ID: d4f5a6b7c8e9
Revises: c3e4f5a6b7d8
Create Date: 2026-12-28 23:25:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d4f5a6b7c8e9"
down_revision = "c3e4f5a6b7d8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_bootstrap_state",
        sa.Column(
            "name",
            sa.String(length=40),
            nullable=False,
            comment="Bootstrap stage identifier (e.g. 'catalog')",
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
            comment="Initialization status: pending, ready, failed",
        ),
        sa.Column(
            "error",
            sa.Text(),
            nullable=True,
            comment="Last initialization failure reason when status is failed",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="When this bootstrap state was last updated (UTC)",
        ),
        sa.PrimaryKeyConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("catalog_bootstrap_state")
