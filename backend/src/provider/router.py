"""Provider CRUD + model-catalog API endpoints"""

from fastapi import APIRouter, Query, status

from src.core.schemas import PaginatedResponse, collection_response
from src.model.dependencies import ModelServiceDep
from src.model.schemas import ModelResponse
from src.provider.dependencies import ProviderModelServiceDep, ProviderServiceDep
from src.provider.models import ProviderCapability
from src.provider.schemas import (
    AvailableModelsResponse,
    ModelActionRequest,
    ModelActionResponse,
    ModelSearchResponse,
    ProviderCreate,
    ProviderFlagsUpdate,
    ProviderModelFilterUpdate,
    ProviderResponse,
    ProviderUpdate,
)

router = APIRouter(prefix="/api/providers", tags=["providers"])


@router.get("", response_model=PaginatedResponse[ProviderResponse])
def list_providers(
    service: ProviderServiceDep,
    capability: ProviderCapability | None = Query(
        default=None,
        description="Filter providers by capability (text, image, embedding)",
    ),
):
    """List configured model providers"""
    return collection_response(service.list_all(capability=capability))


@router.post("", response_model=ProviderResponse, status_code=status.HTTP_201_CREATED)
def create_provider(provider_data: ProviderCreate, service: ProviderServiceDep):
    """Register a new model provider"""
    return service.create(
        name=provider_data.name,
        provider_type=provider_data.provider_type,
        base_url=provider_data.base_url,
        api_key_env_var=provider_data.api_key_env_var,
        capabilities=provider_data.capabilities,
    )


@router.get("/{provider_id}", response_model=ProviderResponse)
def get_provider(provider_id: str, service: ProviderServiceDep):
    """Get provider details by ID"""
    return service.get_by_id(provider_id)


@router.put("/{provider_id}", response_model=ProviderResponse)
def update_provider(provider_id: str, provider_data: ProviderUpdate, service: ProviderServiceDep):
    """Update provider configuration"""
    return service.update(
        provider_id=provider_id,
        name=provider_data.name,
        base_url=provider_data.base_url,
        api_key_env_var=provider_data.api_key_env_var,
        enabled=provider_data.enabled,
        capabilities=provider_data.capabilities,
    )


@router.patch("/{provider_id}/flags", response_model=ProviderResponse)
def update_provider_flags(
    provider_id: str, flag_data: ProviderFlagsUpdate, service: ProviderServiceDep
):
    """Enable or disable a provider"""
    return service.update_flags(provider_id, **flag_data.model_dump())


@router.delete("/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_provider(provider_id: str, service: ProviderServiceDep):
    """Delete a provider when no model routes reference it."""
    service.delete(provider_id)
    return None


@router.get("/{provider_id}/models/available", response_model=AvailableModelsResponse)
def list_available_models(provider_id: str, model_service: ProviderModelServiceDep):
    """List models live-detected on a local provider (Ollama/LM Studio), cache-aware"""
    return model_service.list_available_models(provider_id)


@router.post("/{provider_id}/models/sync", response_model=AvailableModelsResponse)
def sync_provider_models(provider_id: str, model_service: ProviderModelServiceDep):
    """Force a live refresh of a provider's model list, bypassing the cache"""
    return model_service.sync_models(provider_id)


@router.get("/{provider_id}/models/search", response_model=ModelSearchResponse)
def search_provider_models(
    provider_id: str,
    model_service: ProviderModelServiceDep,
    q: str = Query(default="", description="Substring to match against model id or name"),
):
    """Search a provider's live model list by name, ignoring the allow-list filter"""
    return model_service.search_models(provider_id, q)


@router.put("/{provider_id}/models/filter", response_model=AvailableModelsResponse)
def set_provider_model_filter(
    provider_id: str, filter_data: ProviderModelFilterUpdate, model_service: ProviderModelServiceDep
):
    """Set the curated allow-list and return the newly-filtered available models"""
    return model_service.set_allowed_models(provider_id, filter_data.allowed_models)


@router.post("/{provider_id}/models/load", response_model=ModelActionResponse)
def load_provider_model(
    provider_id: str, action_data: ModelActionRequest, model_service: ProviderModelServiceDep
):
    """Load a model into memory on a local provider"""
    return model_service.load_model(provider_id, action_data.model_identifier)


@router.post("/{provider_id}/models/unload", response_model=ModelActionResponse)
def unload_provider_model(
    provider_id: str, action_data: ModelActionRequest, model_service: ProviderModelServiceDep
):
    """Unload a model from memory on a local provider"""
    return model_service.unload_model(provider_id, action_data.model_identifier)


@router.delete("/{provider_id}/models", response_model=ModelActionResponse)
def delete_provider_model(
    provider_id: str,
    model_service: ProviderModelServiceDep,
    model_identifier: str = Query(..., description="Provider-native model identifier"),
):
    """Delete/remove a model from a local provider's registry/filesystem"""
    return model_service.delete_model(provider_id, model_identifier)


@router.post("/{provider_id}/models/persist", response_model=ModelResponse)
def persist_provider_model(
    provider_id: str,
    action_data: ModelActionRequest,
    model_service: ModelServiceDep,
    discovery_service: ProviderModelServiceDep,
):
    """Persist a discovered model and seed its live/models.dev capability metadata."""
    discovered = discovery_service.get_discovered_model(provider_id, action_data.model_identifier)
    return model_service.persist_discovered_model(
        provider_id,
        action_data.model_identifier,
        discovered=discovered,
    )
