"""backfill google and openai image capability

Revision ID: a9f4d2e8c1b0
Revises: c217c3d6dfad
Create Date: 2026-12-29 17:27:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a9f4d2e8c1b0"
down_revision = "c217c3d6dfad"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE providers SET capabilities = ARRAY['text', 'image']::varchar[] "
            "WHERE provider_type IN ('google', 'openai')"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE providers SET capabilities = ARRAY['text']::varchar[] "
            "WHERE provider_type IN ('google', 'openai')"
        )
    )
