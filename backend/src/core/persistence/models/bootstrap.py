"""Catalog initialization state persisted for multi-worker readiness agreement (BE-07)."""

from __future__ import annotations

from datetime import datetime
from typing import final

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.persistence.base_model import Base, utc_now


@final
class CatalogBootstrapState(Base):
    """Singleton status row recording whether catalog seeding completed cleanly."""

    __tablename__ = "catalog_bootstrap_state"

    name: Mapped[str] = mapped_column(
        String(40),
        primary_key=True,
        comment="Bootstrap stage identifier (e.g. 'catalog')",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        comment="Initialization status: pending, ready, failed",
    )
    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Last initialization failure reason when status is failed",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
        comment="When this bootstrap state was last updated (UTC)",
    )
