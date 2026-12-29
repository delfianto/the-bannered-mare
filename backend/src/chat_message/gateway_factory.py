"""Build ProviderGateways for a chat's main + task models with unified eligibility checks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.chat_session.models import Chat
from src.core.exceptions import ValidationError
from src.model.availability import route_availability_error
from src.model.models import ModelRegistry, ModelRoute
from src.provider.text.gateway import ProviderGateway

if TYPE_CHECKING:
    from src.chat_message.snapshot import ChatSnapshot, ModelSnapshot, RouteSnapshot


def resolve_active_route(model: ModelRegistry | ModelSnapshot) -> ModelRoute | RouteSnapshot:
    """Return the model's active route without checking enablement/credentials."""
    route = model.active_route
    if route is None:
        raise ValidationError(f"Model '{model.display_name}' has no active route configured.")
    return route


def resolve_eligible_route(model: ModelRegistry | ModelSnapshot) -> ModelRoute | RouteSnapshot:
    """Validate model, active route, provider enablement, and credentials before dispatch."""
    error = route_availability_error(model, check_credentials=True)
    if error is not None:
        raise ValidationError(error)
    return resolve_active_route(model)


def validate_model_and_key(chat: Chat | ChatSnapshot) -> None:
    """Validate that the chat's main model is eligible for dispatch."""
    if not chat.model:
        raise ValidationError("Chat does not have a valid model assigned.")
    _ = resolve_eligible_route(chat.model)


def build_gateway(chat: Chat | ChatSnapshot, *, check_eligibility: bool = True) -> ProviderGateway:
    """Gateway from the main model's active route + optional preset params.

    Read-only inspection (``preview_prompt``) passes ``check_eligibility=False``.
    """
    if chat.model is None:
        raise ValidationError("Chat does not have a valid model assigned.")
    route = (
        resolve_eligible_route(chat.model)
        if check_eligibility
        else resolve_active_route(chat.model)
    )
    preset_params = chat.preset.parameters if chat.preset else None
    return ProviderGateway(
        route.provider,
        chat.model,
        route.model_identifier,
        preset_parameters=preset_params,
        session_id=chat.id,
    )


def build_task_gateway(
    chat: Chat | ChatSnapshot, *, minimize_reasoning: bool = False
) -> ProviderGateway:
    """Gateway for auxiliary calls (titles, suggestions).

    If ``chat.task_model`` is explicitly configured, it is validated directly and
    never silently falls back to ``chat.model`` when disabled or unkeyed.
    """
    model = chat.task_model if chat.task_model is not None else chat.model
    if model is None:
        raise ValidationError("Chat does not have a valid model assigned.")
    route = resolve_eligible_route(model)
    return ProviderGateway(
        route.provider,
        model,
        route.model_identifier,
        preset_parameters=None,
        minimize_reasoning=minimize_reasoning,
        session_id=chat.id,
    )
