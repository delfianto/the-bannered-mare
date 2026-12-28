"""serialize chat generations and persist alternative reasoning

Revision ID: a1c2e3f4b5d6
Revises: 376b150d6788
Create Date: 2026-12-28 22:50:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a1c2e3f4b5d6"
down_revision = "376b150d6788"
branch_labels = None
depends_on = None


def _repair_duplicate_alternative_ordinals(conn: sa.Connection) -> None:
    """Renumber message_alternatives rows that share (message_id, ordinal).

    Earlier concurrent regenerations counted existing rows without a lock and
    could write duplicates such as [0, 0, 1, 1]. Preserve the visible
    alternative by matching the parent message content (and prior active_index
    when ambiguous), update messages.active_index to its new ordinal, and assign
    contiguous 0..N-1 ordinals via negative temporaries.
    """
    messages_t = sa.table(
        "messages",
        sa.column("id", sa.String),
        sa.column("content", sa.Text),
        sa.column("active_index", sa.Integer),
    )
    alts_t = sa.table(
        "message_alternatives",
        sa.column("id", sa.String),
        sa.column("message_id", sa.String),
        sa.column("content", sa.Text),
        sa.column("ordinal", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    dup_message_ids = list(
        conn.execute(
            sa.select(alts_t.c.message_id)
            .group_by(alts_t.c.message_id, alts_t.c.ordinal)
            .having(sa.func.count() > 1)
            .distinct()
        )
        .scalars()
        .all()
    )

    for message_id in dup_message_ids:
        msg_row = conn.execute(
            sa.select(messages_t.c.content, messages_t.c.active_index).where(
                messages_t.c.id == message_id
            )
        ).first()
        if msg_row is None:
            continue
        msg_content, active_index = msg_row

        rows = conn.execute(
            sa.select(
                alts_t.c.id,
                alts_t.c.content,
                alts_t.c.ordinal,
                alts_t.c.created_at,
            )
            .where(alts_t.c.message_id == message_id)
            .order_by(alts_t.c.ordinal.asc(), alts_t.c.created_at.asc(), alts_t.c.id.asc())
        ).all()
        if not rows:
            continue

        # Identify the visible alternative before renumbering (newest wins ties).
        visible_idx = max(0, min(active_index, len(rows) - 1))
        exact_matches = [
            i for i, row in enumerate(rows) if row.content == msg_content and row.ordinal == active_index
        ]
        content_matches = [i for i, row in enumerate(rows) if row.content == msg_content]
        ordinal_matches = [i for i, row in enumerate(rows) if row.ordinal == active_index]
        if exact_matches:
            visible_idx = exact_matches[-1]
        elif content_matches:
            visible_idx = content_matches[-1]
        elif ordinal_matches:
            visible_idx = ordinal_matches[-1]

        for idx, row in enumerate(rows):
            conn.execute(
                sa.update(alts_t).where(alts_t.c.id == row.id).values(ordinal=-(idx + 1))
            )
        for idx, row in enumerate(rows):
            conn.execute(sa.update(alts_t).where(alts_t.c.id == row.id).values(ordinal=idx))

        conn.execute(
            sa.update(messages_t)
            .where(messages_t.c.id == message_id)
            .values(active_index=visible_idx)
        )


def upgrade() -> None:
    op.add_column(
        "chats",
        sa.Column(
            "transcript_revision",
            sa.Integer(),
            server_default="0",
            nullable=False,
            comment="Monotonic counter incremented on every transcript mutation in this chat",
        ),
    )
    op.add_column(
        "message_alternatives",
        sa.Column(
            "reasoning_content",
            sa.Text(),
            nullable=True,
            comment="Reasoning/thinking content for this alternative",
        ),
    )

    _repair_duplicate_alternative_ordinals(op.get_bind())

    op.create_unique_constraint(
        "uq_message_alternatives_message_ordinal",
        "message_alternatives",
        ["message_id", "ordinal"],
    )

    op.create_table(
        "chat_generation_claims",
        sa.Column(
            "chat_id",
            sa.String(length=12),
            nullable=False,
            comment="Chat currently leased for generation",
        ),
        sa.Column(
            "claim_id",
            sa.String(length=12),
            nullable=False,
            comment="Unique owner token for this generation attempt",
        ),
        sa.Column(
            "source_message_id",
            sa.String(length=12),
            nullable=False,
            comment="Turn this generation responds to",
        ),
        sa.Column(
            "target_message_id",
            sa.String(length=12),
            nullable=True,
            comment="Existing assistant message being regenerated, or NULL for a new reply",
        ),
        sa.Column(
            "expected_revision",
            sa.Integer(),
            nullable=False,
            comment="Chat transcript_revision required when finalizing this generation",
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="When this generation claim was acquired (UTC)",
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="When an abandoned generation claim becomes eligible for recovery (UTC)",
        ),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("chat_id"),
        sa.UniqueConstraint("claim_id"),
    )


def downgrade() -> None:
    op.drop_table("chat_generation_claims")
    op.drop_constraint(
        "uq_message_alternatives_message_ordinal", "message_alternatives", type_="unique"
    )
    op.drop_column("message_alternatives", "reasoning_content")
    op.drop_column("chats", "transcript_revision")
