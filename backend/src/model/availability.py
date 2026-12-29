"""Single source of truth for model/route/provider dispatch eligibility (BE-08)."""

from __future__ import annotations

from typing import Any


def is_route_chain_enabled(model: Any) -> bool:
    """True iff ``model`` has an active route that is enabled, upstream-available, and keyed to an enabled provider."""
    route = model.active_route
    return bool(
        route
        and route.enabled
        and getattr(route, "upstream_available", True)
        and route.provider.enabled
    )


def route_availability_error(
    model: Any,
    *,
    check_credentials: bool = True,
) -> str | None:
    """Return an actionable refusal reason if ``model`` cannot be dispatched, else None."""
    if not model.enabled:
        return f"Model '{model.display_name}' is disabled."
    route = model.active_route
    if route is None:
        return f"Model '{model.display_name}' has no active route configured."
    if not route.enabled:
        return (
            f"The active route for model '{model.display_name}' "
            f"via provider '{route.provider.name}' is disabled."
        )
    if not getattr(route, "upstream_available", True):
        return (
            f"The active route for model '{model.display_name}' "
            f"via provider '{route.provider.name}' is no longer listed upstream."
        )
    provider = route.provider
    if not provider.enabled:
        return f"Provider '{provider.name}' is disabled."
    if check_credentials and not provider.has_api_key():
        env_var_name = provider.get_env_var_name()
        return f"API key not configured for provider '{provider.name}'. Set {env_var_name}"
    return None
