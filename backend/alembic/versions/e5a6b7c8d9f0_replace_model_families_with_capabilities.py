"""Replace model_families FK with model_registry.capabilities and add route upstream_available.

Revision ID: e5a6b7c8d9f0
Revises: d4f5a6b7c8e9
Create Date: 2026-12-29 08:15:00.000000
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5a6b7c8d9f0"
down_revision: str | None = "d4f5a6b7c8e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _build_migrated_capabilities(
    unsupported_raw: object,
    extra_raw: object,
) -> dict[str, object]:
    """Preserve family context/reasoning/tokenizer settings on each model row."""
    extra = json.loads(extra_raw) if isinstance(extra_raw, str) else (extra_raw or {})
    if not isinstance(extra, dict):
        extra = {}
    unsupported = (
        json.loads(unsupported_raw)
        if isinstance(unsupported_raw, str)
        else (unsupported_raw or [])
    )
    caps: dict[str, object] = {"metadata_source": "migrated"}
    if isinstance(unsupported, list) and unsupported:
        caps["unsupported_parameters"] = unsupported
    for key in (
        "context_window",
        "reasoning_mode",
        "supports_vision",
        "supports_function_calling",
        "supports_prompt_caching",
        "tokenizer",
    ):
        if key in extra and extra[key] is not None:
            caps[key] = extra[key]
    return caps


def upgrade() -> None:
    capabilities_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.add_column(
        "model_registry",
        sa.Column(
            "capabilities",
            capabilities_type,
            nullable=True,
            comment="Discovered capability metadata plus user overrides under 'overrides'",
        ),
    )
    op.add_column(
        "model_routing",
        sa.Column(
            "upstream_available",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
            comment="Whether the upstream provider still listed this identifier on the last live sync",
        ),
    )

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            """
            SELECT r.id, f.unsupported_parameters, f.extra_metadata
            FROM model_registry r
            LEFT JOIN model_families f ON f.id = r.model_family_id
            """
        )
    ).fetchall()
    for row_id, unsupported_raw, extra_raw in rows:
        caps = _build_migrated_capabilities(unsupported_raw, extra_raw)
        conn.execute(
            sa.text("UPDATE model_registry SET capabilities = :caps WHERE id = :id"),
            {"caps": json.dumps(caps), "id": row_id},
        )

    op.execute(sa.text("UPDATE model_registry SET capabilities = '{}' WHERE capabilities IS NULL"))

    with op.batch_alter_table("model_registry") as batch_op:
        batch_op.alter_column("capabilities", nullable=False)
        batch_op.drop_index("ix_model_registry_model_family_id")
        batch_op.drop_column("model_family_id")

    with op.batch_alter_table("model_routing") as batch_op:
        batch_op.alter_column("upstream_available", server_default=None)

    op.drop_table("model_families")


def downgrade() -> None:
    op.create_table(
        "model_families",
        sa.Column("id", sa.String(length=12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("family_identifier", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("provider_types", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("unsupported_parameters", sa.JSON(), nullable=False),
        sa.Column("extra_metadata", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("family_identifier"),
    )
    op.create_index("ix_model_families_family_identifier", "model_families", ["family_identifier"])

    with op.batch_alter_table("model_registry") as batch_op:
        batch_op.add_column(sa.Column("model_family_id", sa.String(length=12), nullable=True))
        batch_op.create_index("ix_model_registry_model_family_id", ["model_family_id"])
        batch_op.create_foreign_key(
            "fk_model_registry_model_family_id",
            "model_families",
            ["model_family_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.drop_column("capabilities")

    op.drop_column("model_routing", "upstream_available")
