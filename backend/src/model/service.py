"""Canonical-model (registry) + route business logic (seedless catalog)."""

from typing import TYPE_CHECKING, Any

from src.core.base_service import BaseCrudService, get_or_404
from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.pagination import DEFAULT_PAGE_SIZE
from src.core.persistence import ReadPort, UnitOfWork
from src.model import parameter_validation
from src.model.capabilities import merge_discovered_capabilities, resolve_capabilities
from src.model.lineage import normalize_slug
from src.model.models import ModelRegistry, ModelRoute
from src.model.repository import ModelRepository

if TYPE_CHECKING:
    from src.chat_session.model_snapshot import ChatModelSnapshotService
    from src.provider.models import Provider
    from src.provider.schemas import DiscoveredModel


def _capabilities_from_discovered(discovered: DiscoveredModel | None) -> dict[str, Any]:
    """Extract persistable capability fields from a live/models.dev ``DiscoveredModel``."""
    if discovered is None:
        return {}
    data: dict[str, Any] = {}
    if discovered.max_context_length is not None:
        data["context_window"] = discovered.max_context_length
    if discovered.max_output_tokens is not None:
        data["max_output_tokens"] = discovered.max_output_tokens
    if discovered.supported_parameters is not None:
        data["supported_parameters"] = list(discovered.supported_parameters)
    if discovered.supports_vision is not None:
        data["supports_vision"] = discovered.supports_vision
    if discovered.supports_reasoning is not None:
        data["reasoning_mode"] = "optional" if discovered.supports_reasoning else "none"
    if discovered.supports_tools is not None:
        data["supports_function_calling"] = discovered.supports_tools
    if discovered.metadata_source is not None:
        data["metadata_source"] = discovered.metadata_source
    return data


class ModelService(BaseCrudService[ModelRegistry, ModelRepository]):
    """Service for canonical-model + route business logic (inherits get_by_id/delete)."""

    def __init__(
        self,
        model_repo: ModelRepository,
        provider_reader: ReadPort[Provider],
        chat_snapshot: ChatModelSnapshotService,
        uow: UnitOfWork | None = None,
    ):
        super().__init__(model_repo, uow or UnitOfWork(model_repo.db), "Model")
        self.provider_reader = provider_reader
        self.chat_snapshot = chat_snapshot

    def list_all(self) -> list[ModelRegistry]:
        """List all canonical models (insertion order)."""
        return self.repo.find_all()

    def list_paginated(
        self, limit: int = DEFAULT_PAGE_SIZE, offset: int = 0, filters: dict[str, Any] | None = None
    ) -> tuple[list[ModelRegistry], int]:
        """List canonical models with pagination and filtering."""
        return self.repo.find_paginated_with_count(limit, offset, filters=filters)

    # ── Validation ───────────────────────────────────────────
    def _validate_route(self, provider_id: str, model_identifier: str) -> Provider:
        """A route's provider must exist, be keyed, and not duplicate this identifier."""
        provider = get_or_404(self.provider_reader, provider_id, "Provider")
        if not provider.has_api_key():
            raise ValidationError(
                f"Cannot add route: Provider '{provider.name}' requires "
                f"{provider.get_env_var_name()} environment variable."
            )
        existing = self.repo.find_route_by_provider_identifier(provider_id, model_identifier)
        if existing:
            raise ConflictError(
                f"A route already exists for '{model_identifier}' on provider '{provider.name}'."
            )
        return provider

    def _resolve_create_identity(
        self,
        slug: str | None,
        original_identifier: str | None,
        routes: list[dict[str, Any]],
    ) -> tuple[str, str]:
        """Derive slug and original_identifier from the first route when omitted."""
        first_identifier = routes[0]["model_identifier"] if routes else None
        if not original_identifier:
            original_identifier = first_identifier
        if not slug and first_identifier:
            slug = normalize_slug(first_identifier)
        if not slug:
            raise ValidationError("A slug or at least one route is required to create a model.")
        if not original_identifier:
            original_identifier = slug
        if self.repo.find_by_slug(slug):
            raise ConflictError(f"A model with slug '{slug}' already exists.")
        return slug, original_identifier

    def _validate_create_routes(self, routes: list[dict[str, Any]]) -> list[Provider]:
        """Validate every route up front so creation never leaves partial state."""
        seen_providers: set[str] = set()
        providers: list[Provider] = []
        for route in routes:
            if route["provider_id"] in seen_providers:
                raise ValidationError("A model can have at most one route per provider.")
            seen_providers.add(route["provider_id"])
            providers.append(self._validate_route(route["provider_id"], route["model_identifier"]))
        return providers

    def _persist_routes(
        self,
        registry: ModelRegistry,
        routes: list[dict[str, Any]],
        active_provider_id: str | None,
    ) -> None:
        """Create initial routes and point active_route_id at the chosen (or first) route."""
        created_routes = [
            self.repo.add_route(
                ModelRoute(
                    model_registry_id=registry.id,
                    provider_id=route["provider_id"],
                    model_identifier=route["model_identifier"],
                    enabled=route.get("enabled", True),
                )
            )
            for route in routes
        ]
        if created_routes:
            active = next(
                (r for r in created_routes if r.provider_id == active_provider_id),
                created_routes[0],
            )
            registry.active_route_id = active.id

    # ── Registry CRUD ────────────────────────────────────────
    def create(
        self,
        display_name: str,
        routes: list[dict[str, Any]] | None = None,
        slug: str | None = None,
        original_identifier: str | None = None,
        template_id: str | None = None,
        parameters: dict[str, Any] | None = None,
        capabilities: dict[str, Any] | None = None,
        enabled: bool = True,
        active_provider_id: str | None = None,
    ) -> ModelRegistry:
        """Create a canonical model plus its initial route(s)."""
        parameters = parameters or {}
        capabilities = capabilities or {}
        routes = routes or []

        slug, original_identifier = self._resolve_create_identity(slug, original_identifier, routes)
        providers = self._validate_create_routes(routes)
        provider_type = providers[0].provider_type.value if providers else None

        profile = resolve_capabilities(
            original_identifier, stored=capabilities, provider_type=provider_type
        )
        parameter_validation.validate_parameters(parameters, profile)

        registry = self.repo.create(
            ModelRegistry(
                slug=slug,
                display_name=display_name,
                original_identifier=original_identifier,
                template_id=template_id,
                parameters=parameters,
                capabilities=capabilities,
                enabled=enabled,
            )
        )
        self._persist_routes(registry, routes, active_provider_id)
        self.uow.commit()
        self.repo.refresh(registry)
        return registry

    def persist_discovered_model(
        self,
        provider_id: str,
        model_identifier: str,
        *,
        discovered: DiscoveredModel | None = None,
    ) -> ModelRegistry:
        """Persist a discovered model and refresh its live capability metadata."""
        discovered_caps = _capabilities_from_discovered(discovered)

        existing_route = self.repo.find_route_by_provider_identifier(provider_id, model_identifier)
        if existing_route:
            existing_route.upstream_available = True
            registry = self.get_by_id(existing_route.model_registry_id)
            if discovered_caps:
                registry.capabilities = merge_discovered_capabilities(
                    registry.capabilities, discovered_caps
                )
            self.uow.commit()
            self.repo.refresh(registry)
            return registry

        slug = normalize_slug(model_identifier)
        registry = self.repo.find_by_slug(slug)
        if registry:
            if discovered_caps:
                registry.capabilities = merge_discovered_capabilities(
                    registry.capabilities, discovered_caps
                )
            return self.add_route(
                registry.id, provider_id=provider_id, model_identifier=model_identifier
            )

        friendly_name = (
            discovered.display_name
            if discovered and discovered.display_name
            else model_identifier.replace(":", " ").replace("-", " ").replace("/", " ").title()
        )
        return self.create(
            display_name=friendly_name[:100],
            routes=[{"provider_id": provider_id, "model_identifier": model_identifier}],
            slug=slug,
            capabilities=discovered_caps,
            enabled=True,
        )

    def _validate_update(
        self,
        model: ModelRegistry,
        slug: str | None,
        original_identifier: str | None,
        parameters: dict[str, Any] | None,
        capabilities: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """Validate every mutable constraint up front so rejected updates write nothing."""
        if slug is not None and slug != model.slug and self.repo.find_by_slug(slug):
            raise ConflictError(f"A model with slug '{slug}' already exists.")

        new_parameters: dict[str, Any] | None = None
        if parameters is not None and (parameters != model.parameters or capabilities is not None):
            target_caps = capabilities if capabilities is not None else model.capabilities
            target_id = original_identifier or model.original_identifier
            provider_type = (
                model.active_route.provider.provider_type.value
                if model.active_route and model.active_route.provider
                else None
            )
            profile = resolve_capabilities(
                target_id, stored=target_caps, provider_type=provider_type
            )
            parameter_validation.validate_parameters(parameters, profile)
            new_parameters = parameters

        return new_parameters

    def _apply_update_fields(
        self,
        model: ModelRegistry,
        *,
        slug: str | None,
        display_name: str | None,
        original_identifier: str | None,
        template_id: str | None,
        enabled: bool | None,
        capabilities: dict[str, Any] | None,
        new_parameters: dict[str, Any] | None,
    ) -> None:
        """Apply validated updates (including the cross-domain chat rename) on one session."""
        if display_name is not None:
            model.display_name = display_name
            self.chat_snapshot.refresh_model_name(model.id, display_name)
        if slug is not None:
            model.slug = slug
        if original_identifier is not None:
            model.original_identifier = original_identifier
        if template_id is not None:
            model.template_id = template_id
        if enabled is not None:
            model.enabled = enabled
        if capabilities is not None:
            model.capabilities = capabilities
        if new_parameters is not None:
            model.parameters = new_parameters

    def update(
        self,
        model_id: str,
        slug: str | None = None,
        display_name: str | None = None,
        original_identifier: str | None = None,
        template_id: str | None = None,
        parameters: dict[str, Any] | None = None,
        capabilities: dict[str, Any] | None = None,
        enabled: bool | None = None,
    ) -> ModelRegistry:
        """Update canonical-model fields (routes are managed separately)."""
        model = self.get_by_id(model_id)
        new_parameters = self._validate_update(
            model, slug, original_identifier, parameters, capabilities
        )
        self._apply_update_fields(
            model,
            slug=slug,
            display_name=display_name,
            original_identifier=original_identifier,
            template_id=template_id,
            enabled=enabled,
            capabilities=capabilities,
            new_parameters=new_parameters,
        )
        updated = self.repo.update(model)
        self.uow.commit()
        return updated

    def update_flags(self, model_id: str, enabled: bool | None = None) -> ModelRegistry:
        """Toggle the canonical model's enabled flag."""
        model = self.get_by_id(model_id)
        if enabled is not None:
            model.enabled = enabled
        updated = self.repo.update(model)
        self.uow.commit()
        return updated

    # ── Route management ─────────────────────────────────────
    def add_route(
        self, model_id: str, provider_id: str, model_identifier: str, enabled: bool = True
    ) -> ModelRegistry:
        """Add a provider route; make it active if the model had none."""
        model = self.get_by_id(model_id)
        if self.repo.find_route_by_registry_provider(model.id, provider_id):
            raise ConflictError("This model already has a route on that provider.")
        self._validate_route(provider_id, model_identifier)

        route = self.repo.add_route(
            ModelRoute(
                model_registry_id=model.id,
                provider_id=provider_id,
                model_identifier=model_identifier,
                enabled=enabled,
                upstream_available=True,
            )
        )
        if model.active_route_id is None:
            model.active_route_id = route.id

        self.uow.commit()
        self.repo.refresh(model)
        return model

    def delete_route(self, model_id: str, route_id: str) -> ModelRegistry:
        """Remove a route; repoint the active route if it was the one removed."""
        model = self.get_by_id(model_id)
        route = self.repo.find_route_by_id(route_id)
        if not route or route.model_registry_id != model.id:
            raise NotFoundError(f"Route '{route_id}' not found for this model.")

        if model.active_route_id == route.id:
            remaining = [r for r in model.routes if r.id != route.id]
            model.active_route_id = remaining[0].id if remaining else None
            self.repo.update(model)

        self.repo.delete_route(route)
        self.uow.commit()
        self.repo.refresh(model)
        return model

    def set_active_route(self, model_id: str, route_id: str) -> ModelRegistry:
        """Flip which route the model resolves to (redirects every chat using it)."""
        model = self.get_by_id(model_id)
        route = self.repo.find_route_by_id(route_id)
        if not route or route.model_registry_id != model.id:
            raise NotFoundError(f"Route '{route_id}' not found for this model.")
        model.active_route_id = route.id
        self.repo.update(model)
        self.uow.commit()
        self.repo.refresh(model)
        return model
