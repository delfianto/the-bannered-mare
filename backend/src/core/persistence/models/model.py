"""ModelRegistry and ModelRoute ORM models.

Two tiers describe a model:

- ``ModelRegistry`` — the canonical model (SKU) users pick: a provider-independent
  identity, concrete parameter values, resolved live/``models.dev`` capabilities
  (plus user overrides), a default template, and a pointer to the active route.
- ``ModelRoute`` — one provider binding (provider + the identifier that provider
  uses) plus whether the upstream ``/models`` listing still advertises it.
"""

# Bidirectional ORM relationships form TYPE_CHECKING-only import cycles with no
# runtime import edge; the file-level cycle report would be a false positive here.
# pyright: reportImportCycles=false
from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.persistence.models._base import BaseModel, mutable_json

if TYPE_CHECKING:
    from src.core.persistence.models.chat import Chat
    from src.core.persistence.models.prompt import PromptTemplate
    from src.core.persistence.models.provider import Provider
    from src.model.capabilities import CapabilityProfile


@final
class ModelRegistry(BaseModel):
    """Canonical model (SKU): identity + parameter values + capabilities + active route."""

    __tablename__ = "model_registry"

    slug: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        comment="Provider-independent identity of the canonical model (e.g. 'deepseek-v4-pro')",
    )
    display_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Display name of the canonical model"
    )
    original_identifier: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Native/canonical identifier as the originating lab names it",
    )
    template_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("prompt_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Default prompt template for this model",
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(mutable_json()),
        default=dict,
        nullable=False,
        comment="Per-model overrides for sampling and generation parameters",
    )
    capabilities: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(mutable_json()),
        default=dict,
        nullable=False,
        comment="Discovered capability metadata plus user overrides under 'overrides'",
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Whether this model is currently available for use",
    )
    # Which route the model is currently reached through. Circular FK with
    # model_routing (routes point back at the registry); use_alter defers the
    # constraint so the two tables can be created in any order.
    active_route_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey(
            "model_routing.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_model_registry_active_route",
        ),
        nullable=True,
        comment="The active route: which provider binding this model resolves to",
    )

    template: Mapped[PromptTemplate | None] = relationship(back_populates="models")
    routes: Mapped[list[ModelRoute]] = relationship(
        back_populates="model_registry",
        cascade="all, delete-orphan",
        foreign_keys="ModelRoute.model_registry_id",
    )
    # post_update breaks the registry<->route write cycle on insert/delete.
    active_route: Mapped[ModelRoute | None] = relationship(
        foreign_keys=[active_route_id], post_update=True
    )
    # Chat has two FKs to model_registry (model_id + task_model_id); scope this
    # reverse collection to the primary model_id.
    chats: Mapped[list[Chat]] = relationship(back_populates="model", foreign_keys="Chat.model_id")

    @property
    def provider_enabled(self) -> bool:
        """Reachable only if active route exists, is enabled & upstream-available, and provider is enabled."""
        from src.model.availability import is_route_chain_enabled

        return is_route_chain_enabled(self)

    @property
    def resolved_capabilities(self) -> CapabilityProfile:
        """Resolve effective capabilities from archetype, discovered metadata, and overrides."""
        from src.model.capabilities import resolve_capabilities

        provider_type: str | None = None
        route = self.active_route
        if route is not None and route.provider is not None:
            provider_type = route.provider.provider_type.value
        return resolve_capabilities(
            self.original_identifier,
            stored=self.capabilities,
            provider_type=provider_type,
        )


@final
class ModelRoute(BaseModel):
    """One provider binding for a canonical model: a provider + the identifier it uses."""

    __tablename__ = "model_routing"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_identifier", name="uq_route_provider_identifier"),
        UniqueConstraint("model_registry_id", "provider_id", name="uq_route_registry_provider"),
    )

    model_registry_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("model_registry.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Canonical model this route belongs to",
    )
    provider_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("providers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Provider this route reaches the model through",
    )
    model_identifier: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        comment="Provider-specific model identifier (e.g. 'deepseek/deepseek-v4-pro')",
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, comment="Whether this route is usable"
    )
    upstream_available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Whether the upstream provider still listed this identifier on the last live sync",
    )

    model_registry: Mapped[ModelRegistry] = relationship(
        back_populates="routes", foreign_keys=[model_registry_id]
    )
    provider: Mapped[Provider] = relationship(back_populates="model_routes")
