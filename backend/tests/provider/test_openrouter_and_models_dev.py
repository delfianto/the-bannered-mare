"""Tests for OpenRouter metadata discovery, models.dev cache, and route reconciliation."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from sqlalchemy.orm import Session
from src.core.config import settings
from src.core.persistence.enums import ProviderType
from src.model.availability import is_route_chain_enabled, route_availability_error
from src.model.models import ModelRegistry, ModelRoute
from src.provider.models import Provider
from src.provider.repository import ProviderRepository
from src.provider.schemas import DiscoveredModel
from src.provider.text.discovery import OpenRouterDiscoveryClient
from src.provider.text.model_cache import ModelListCache
from src.provider.text.model_service import ProviderModelService
from src.provider.text.models_dev import ModelsDevCatalog


def test_openrouter_discovery_preserves_rich_metadata() -> None:
    payload = {
        "data": [
            {
                "id": "anthropic/claude-opus-4.8",
                "name": "Anthropic: Claude Opus 4.8",
                "context_length": 1_000_000,
                "top_provider": {"max_completion_tokens": 128_000},
                "supported_parameters": ["reasoning", "tools", "max_tokens"],
                "architecture": {"input_modalities": ["text", "image"]},
            }
        ]
    }
    mock_resp = MagicMock()
    mock_resp.json.return_value = payload
    mock_resp.raise_for_status.return_value = None

    with patch("src.provider.text.discovery.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
        models = OpenRouterDiscoveryClient().list_models("https://openrouter.ai/api/v1", "sk-or")

    assert len(models) == 1
    m = models[0]
    assert m.identifier == "anthropic/claude-opus-4.8"
    assert m.max_context_length == 1_000_000
    assert m.max_output_tokens == 128_000
    assert m.supported_parameters == ["reasoning", "tools", "max_tokens"]
    assert m.supports_vision is True
    assert m.supports_reasoning is True
    assert m.supports_tools is True
    assert m.metadata_source == "openrouter"


def test_models_dev_catalog_caches_and_survives_offline_errors(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings.models_dev, "enabled", True)
    monkeypatch.setattr(settings.models_dev, "ttl_seconds", 86400)
    cache_path = tmp_path / "models_dev.json"
    catalog = ModelsDevCatalog(cache_path)

    payload = {
        "openai": {
            "models": {
                "gpt-5.6": {
                    "limit": {"context": 400_000, "output": 128_000},
                    "reasoning": True,
                    "tool_call": True,
                    "modalities": {"input": ["text", "image"]},
                }
            }
        }
    }
    mock_resp = MagicMock()
    mock_resp.json.return_value = payload
    mock_resp.raise_for_status.return_value = None

    with patch("src.provider.text.models_dev.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
        hit = catalog.lookup(ProviderType.OPENAI, "gpt-5.6")

    assert hit is not None
    assert hit.context_window == 400_000
    assert hit.max_output_tokens == 128_000
    assert hit.supports_vision is True
    assert hit.supports_reasoning is True
    assert cache_path.exists()

    # Fresh instance hydrates from disk even when network fails.
    offline_catalog = ModelsDevCatalog(cache_path)
    with patch(
        "src.provider.text.models_dev.httpx.Client", side_effect=httpx.ConnectError("offline")
    ):
        offline_hit = offline_catalog.lookup(ProviderType.OPENAI, "gpt-5.6")
    assert offline_hit is not None and offline_hit.context_window == 400_000


def test_live_sync_marks_vanished_routes_unavailable_without_deleting(
    db: Session, monkeypatch
) -> None:
    monkeypatch.setattr(settings.models_dev, "enabled", False)
    provider = Provider(name="LM Studio", provider_type=ProviderType.LMSTUDIO)
    db.add(provider)
    db.flush()

    model = ModelRegistry(slug="kept", display_name="Kept", original_identifier="kept")
    db.add(model)
    db.flush()
    route_kept = ModelRoute(
        model_registry_id=model.id, provider_id=provider.id, model_identifier="kept"
    )
    model_gone = ModelRegistry(slug="gone", display_name="Gone", original_identifier="gone")
    db.add(model_gone)
    db.flush()
    route_gone = ModelRoute(
        model_registry_id=model_gone.id, provider_id=provider.id, model_identifier="gone"
    )
    db.add_all([route_kept, route_gone])
    db.flush()
    model.active_route_id = route_kept.id
    model_gone.active_route_id = route_gone.id
    db.commit()

    live = [DiscoveredModel(identifier="kept", display_name="Kept", state="loaded")]
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type("_C", (), {"list_models": lambda self, base_url, api_key=None: live})(),
    )
    svc = ProviderModelService(ProviderRepository(db), ModelListCache())
    svc.sync_models(provider.id)

    db.expire_all()
    reloaded_kept = db.get(ModelRegistry, model.id)
    reloaded_gone = db.get(ModelRegistry, model_gone.id)
    assert reloaded_kept is not None and reloaded_gone is not None
    assert reloaded_kept.active_route is not None and reloaded_kept.active_route.upstream_available
    assert (
        reloaded_gone.active_route is not None and not reloaded_gone.active_route.upstream_available
    )
    assert is_route_chain_enabled(reloaded_gone) is False
    error = route_availability_error(reloaded_gone, check_credentials=False)
    assert error is not None and "no longer listed upstream" in error

    # Model reappearing upstream restores availability automatically.
    reappeared = [*live, DiscoveredModel(identifier="gone", display_name="Gone", state="loaded")]
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type(
            "_C", (), {"list_models": lambda self, base_url, api_key=None: reappeared}
        )(),
    )
    svc.sync_models(provider.id)
    db.expire_all()
    reloaded_gone = db.get(ModelRegistry, model_gone.id)
    assert reloaded_gone is not None and reloaded_gone.active_route is not None
    assert reloaded_gone.active_route.upstream_available is True


def test_models_dev_lookup_supports_custom_bare_ids(tmp_path) -> None:
    import json

    from src.provider.text.models_dev import ModelsDevCatalog

    cache_file = tmp_path / "models_dev.json"
    cache_file.write_text(
        json.dumps(
            {
                "deepseek": {
                    "models": {
                        "deepseek-r1": {
                            "limit": {"context": 64000, "output": 8192},
                            "modalities": {"input": ["text"]},
                            "reasoning": True,
                            "tool_call": False,
                        }
                    }
                }
            }
        )
    )
    catalog = ModelsDevCatalog(cache_file)
    hit = catalog.lookup(ProviderType.CUSTOM, "deepseek-r1")
    assert hit is not None
    assert hit.context_window == 64000
    assert hit.max_output_tokens == 8192
    assert hit.supports_reasoning is True
    assert hit.supports_tools is False
