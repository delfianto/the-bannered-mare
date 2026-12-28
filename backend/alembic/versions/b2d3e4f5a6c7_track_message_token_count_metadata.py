"""track message token count metadata

Revision ID: b2d3e4f5a6c7
Revises: a1c2e3f4b5d6
Create Date: 2026-12-28 23:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b2d3e4f5a6c7"
down_revision = "a1c2e3f4b5d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "token_count_tokenizer",
            sa.String(length=120),
            nullable=True,
            comment="Tokenizer identifier that produced token_count",
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "token_count_hash",
            sa.String(length=16),
            nullable=True,
            comment="Digest of the content that produced token_count",
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "token_count_hash")
    op.drop_column("messages", "token_count_tokenizer")
