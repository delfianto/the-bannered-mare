"""Pure request-parameter/reasoning resolution for provider calls.

Extracted from ``ProviderGateway`` so the merge/strip logic is a pure function of
the model registry + preset overrides — unit-testable without constructing a
gateway or mocking a provider.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, cast

from src.core.persistence.enums import ReasoningMode
from src.model.models import ModelRegistry

if TYPE_CHECKING:
    from src.chat_message.snapshot import ModelSnapshot

logger = logging.getLogger(__name__)


def _apply_family_defaults(effective_params: dict[str, Any], family: Any) -> None:
    if not family:
        return
    for param_key, cfg in (family.parameters or {}).items():
        if "default" in cfg and cfg["default"] is not None:
            effective_params[param_key] = cfg["default"]


def _strip_unsupported_parameters(
    effective_params: dict[str, Any],
    registry: ModelRegistry | ModelSnapshot,
    family: Any,
) -> None:
    # Drop parameters the family explicitly rejects before they reach the
    # provider. Family defaults never include these — only a model/preset
    # override can, so a stale loadout can't 400 the request (e.g. temperature
    # on a reasoning model, stop on Grok). The UI warns the user separately.
    if not family or not family.unsupported_parameters:
        return
    unsupported = set(family.unsupported_parameters)
    dropped = [key for key in effective_params if key in unsupported]
    for key in dropped:
        del effective_params[key]
    if dropped:
        logger.info(
            "Stripped unsupported parameters %s for model %s (family %s)",
            dropped,
            registry.display_name,
            family.family_identifier,
        )


def _strip_negative_seed(effective_params: dict[str, Any]) -> None:
    # Remove negative seeds (e.g., -1 for random seed) since APIs expect unsigned/positive ints.
    seed_val = effective_params.get("seed")
    if isinstance(seed_val, (int, float)) and seed_val < 0:
        del effective_params["seed"]


def resolve_effective_parameters(
    registry: ModelRegistry | ModelSnapshot, preset_parameters: dict[str, Any] | None
) -> dict[str, Any]:
    """Merge capability defaults → Model overrides → Preset overrides."""
    effective_params: dict[str, Any] = {}
    capabilities = registry.resolved_capabilities

    _apply_family_defaults(effective_params, capabilities)
    if registry.parameters:
        effective_params.update(cast(Any, registry.parameters))
    if preset_parameters:
        effective_params.update(preset_parameters)

    _strip_unsupported_parameters(effective_params, registry, capabilities)
    _strip_negative_seed(effective_params)
    return effective_params


def should_minimize_reasoning(
    registry: ModelRegistry | ModelSnapshot, minimize_reasoning: bool
) -> bool:
    """Whether to signal reasoning-off to the adapter for this call."""
    if not minimize_reasoning:
        return False
    capabilities = registry.resolved_capabilities
    return bool(capabilities and capabilities.reasoning_mode == ReasoningMode.OPTIONAL)
