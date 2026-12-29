"""Data access layer for Provider entities"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.persistence import NamedRepository
from src.provider.models import Provider, ProviderCapability, ProviderType


class ProviderRepository(NamedRepository[Provider]):
    """Repository for Provider data access with custom queries"""

    def __init__(self, db: Session):
        """Initialize Provider repository"""
        super().__init__(db, Provider)

    def find_by_capability(self, capability: ProviderCapability) -> list[Provider]:
        """Return providers exposing ``capability`` (filtered in Python for SQLite/PG parity)."""
        return [p for p in self.find_all() if p.has_capability(capability)]

    def find_by_type(self, provider_type: str | ProviderType) -> Provider | None:
        """
        Find a provider by its type.

        Args:
            provider_type: The provider type to search for (string or enum)

        Returns:
            Provider if found, None otherwise
        """
        if isinstance(provider_type, str):
            provider_type = ProviderType(provider_type)

        stmt = select(Provider).where(Provider.provider_type == provider_type)
        return self.db.execute(stmt).scalars().first()

    def reconcile_route_availability(self, provider: Provider, live_identifiers: set[str]) -> None:
        """Update ``upstream_available`` on existing routes to match a successful live sync."""
        for route in provider.model_routes:
            available = route.model_identifier in live_identifiers
            if route.upstream_available != available:
                route.upstream_available = available
