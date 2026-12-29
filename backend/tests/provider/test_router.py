"""Tests for provider router"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from src.model import ModelRegistry, ModelRoute
from src.provider import DiscoveredModel, Provider, ProviderType


def test_list_providers_empty(client: TestClient) -> None:
    """Test listing providers"""
    response = client.get("/api/providers")
    assert response.status_code == 200
    data = response.json()
    # Unified list envelope: { items, meta } (PaginatedResponse), not a bare list.
    assert data["items"] == []
    assert "meta" in data


def test_create_provider(client: TestClient) -> None:
    """Test creating a provider"""
    payload = {
        "name": "Custom",
        "provider_type": "custom",
        "base_url": "https://api.example.com",
        "api_key_env_var": "CUSTOM_KEY",
    }
    response = client.post("/api/providers", json=payload)
    assert response.status_code == 201
    assert response.json()["name"] == "Custom"


def test_get_provider(client: TestClient, db: Session) -> None:
    """Test getting a provider by ID"""
    provider = Provider(name="GetMe", provider_type=ProviderType.OPENAI)
    db.add(provider)
    db.commit()
    db.refresh(provider)

    response = client.get(f"/api/providers/{provider.id}")
    assert response.status_code == 200
    assert response.json()["name"] == "GetMe"


def test_delete_provider_zero_routes_and_conflict(client: TestClient, db: Session) -> None:
    """DELETE /api/providers/{id} succeeds with zero routes and returns 409 when routed."""
    unused = Provider(name="Unused", provider_type=ProviderType.OPENAI)
    routed = Provider(name="Routed", provider_type=ProviderType.OPENAI)
    db.add_all([unused, routed])
    db.flush()
    registry = ModelRegistry(
        slug="m1",
        display_name="M1",
        original_identifier="m1",
    )
    db.add(registry)
    db.flush()
    db.add(
        ModelRoute(
            model_registry_id=registry.id,
            provider_id=routed.id,
            model_identifier="m1",
        )
    )
    db.commit()

    assert client.delete(f"/api/providers/{unused.id}").status_code == 204
    assert client.get(f"/api/providers/{unused.id}").status_code == 404
    assert client.delete(f"/api/providers/{routed.id}").status_code == 409
    assert client.delete("/api/providers/does-not-exist").status_code == 404


def test_capability_filtering_and_custom_validation(client: TestClient, db: Session) -> None:
    """Providers filter by capability; built-in capabilities stay locked."""
    text_only = Provider(name="OpenAI", provider_type=ProviderType.OPENAI, capabilities=["text"])
    both = Provider(
        name="Arli AI", provider_type=ProviderType.ARLIAI, capabilities=["text", "image"]
    )
    db.add_all([text_only, both])
    db.commit()

    img_res = client.get("/api/providers?capability=image")
    assert img_res.status_code == 200
    assert [item["name"] for item in img_res.json()["items"]] == ["Arli AI"]

    custom = client.post(
        "/api/providers",
        json={
            "name": "Local SD",
            "provider_type": "custom",
            "base_url": "http://localhost:7860",
            "api_key_env_var": "LOCAL_SD_API_KEY",
            "capabilities": ["image"],
        },
    )
    assert custom.status_code == 201
    assert custom.json()["capabilities"] == ["image"]

    rejected = client.post(
        "/api/providers",
        json={
            "name": "Bad OpenAI",
            "provider_type": "openai",
            "capabilities": ["image"],
        },
    )
    assert rejected.status_code == 422


def _make_ollama_provider(db: Session) -> Provider:
    provider = Provider(
        name="Ollama", provider_type=ProviderType.OLLAMA, base_url="http://localhost:11434"
    )
    db.add(provider)
    db.commit()
    db.refresh(provider)
    return provider


def test_list_available_models_unsupported_provider_type(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cloud providers don't support model auto-detection when mock returned client is None"""
    provider = Provider(name="OpenAI", provider_type=ProviderType.OPENAI)
    db.add(provider)
    db.commit()
    db.refresh(provider)

    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: None,
    )

    response = client.get(f"/api/providers/{provider.id}/models/available")
    assert response.status_code == 422


def test_list_available_models(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    models = [DiscoveredModel(identifier="llama3:8b", display_name="llama3:8b", state="loaded")]
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type("_C", (), {"list_models": lambda self, base_url, api_key=None: models})(),
    )

    response = client.get(f"/api/providers/{provider.id}/models/available")
    assert response.status_code == 200
    data = response.json()
    assert data["provider_id"] == provider.id
    assert data["models"][0]["identifier"] == "llama3:8b"
    assert data["from_cache"] is False


def test_sync_provider_models(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type("_C", (), {"list_models": lambda self, base_url, api_key=None: []})(),
    )

    response = client.post(f"/api/providers/{provider.id}/models/sync")
    assert response.status_code == 200
    assert response.json()["from_cache"] is False


def test_load_provider_model(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    calls: list[str] = []
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type(
            "_C", (), {"load_model": lambda self, base_url, identifier: calls.append(identifier)}
        )(),
    )

    response = client.post(
        f"/api/providers/{provider.id}/models/load", json={"model_identifier": "llama3:8b"}
    )
    assert response.status_code == 200
    assert response.json() == {"model_identifier": "llama3:8b", "action": "loaded"}
    assert calls == ["llama3:8b"]


def test_unload_provider_model(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    calls: list[str] = []
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type(
            "_C",
            (),
            {"unload_model": lambda self, base_url, identifier: calls.append(identifier)},
        )(),
    )

    response = client.post(
        f"/api/providers/{provider.id}/models/unload", json={"model_identifier": "llama3:8b"}
    )
    assert response.status_code == 200
    assert response.json() == {"model_identifier": "llama3:8b", "action": "unloaded"}
    assert calls == ["llama3:8b"]


def test_search_provider_models(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    models = [
        DiscoveredModel(identifier="gpt-4o", display_name="GPT-4o", state="loaded"),
        DiscoveredModel(identifier="gpt-4o-mini", display_name="GPT-4o mini", state="loaded"),
        DiscoveredModel(identifier="claude-3", display_name="Claude 3", state="loaded"),
    ]
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type("_C", (), {"list_models": lambda self, base_url, api_key=None: models})(),
    )

    response = client.get(f"/api/providers/{provider.id}/models/search", params={"q": "gpt-4o"})
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "gpt-4o"
    assert [m["identifier"] for m in data["models"]] == ["gpt-4o", "gpt-4o-mini"]


def test_set_provider_model_filter(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _make_ollama_provider(db)
    models = [
        DiscoveredModel(identifier="keep:1", display_name="Keep One", state="loaded"),
        DiscoveredModel(identifier="drop:2", display_name="Drop Two", state="loaded"),
    ]
    monkeypatch.setattr(
        "src.provider.text.model_service.get_discovery_client",
        lambda _t: type("_C", (), {"list_models": lambda self, base_url, api_key=None: models})(),
    )

    response = client.put(
        f"/api/providers/{provider.id}/models/filter",
        json={"allowed_models": ["keep:1", "keep:1", "  "]},
    )
    assert response.status_code == 200
    assert [m["identifier"] for m in response.json()["models"]] == ["keep:1"]

    # Filter persisted on the provider (deduped, blanks removed)
    provider_resp = client.get(f"/api/providers/{provider.id}")
    assert provider_resp.json()["allowed_models"] == ["keep:1"]


# ── persist (attach a discovered model to the canonical registry) ─────────────


def _local_provider(db: Session, name: str = "LM Studio") -> Provider:
    provider = Provider(name=name, provider_type=ProviderType.LMSTUDIO)
    db.add(provider)
    db.commit()
    db.refresh(provider)
    return provider


def test_persist_creates_new_registry(client: TestClient, db: Session) -> None:
    """Persisting an unknown identifier creates a canonical model with one route."""
    provider = _local_provider(db)

    response = client.post(
        f"/api/providers/{provider.id}/models/persist",
        json={"model_identifier": "custom-model-v1"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["slug"] == "custom-model-v1"
    assert len(data["routes"]) == 1
    assert data["routes"][0]["provider_id"] == provider.id
    assert data["routes"][0]["model_identifier"] == "custom-model-v1"
    assert data["active_route_id"] == data["routes"][0]["id"]


def test_persist_attaches_route_to_existing_registry_by_slug(
    client: TestClient, db: Session
) -> None:
    """A second provider serving the same slug is added as a route to the existing model."""
    provider1 = _local_provider(db, name="LM Studio A")
    provider2 = _local_provider(db, name="LM Studio B")

    registry = ModelRegistry(
        slug="shared-model",
        display_name="Shared Model",
        original_identifier="shared-model",
    )
    db.add(registry)
    db.flush()
    route = ModelRoute(
        model_registry_id=registry.id,
        provider_id=provider1.id,
        model_identifier="shared-model",
    )
    db.add(route)
    db.flush()
    registry.active_route_id = route.id
    db.commit()
    db.refresh(registry)

    response = client.post(
        f"/api/providers/{provider2.id}/models/persist",
        json={"model_identifier": "shared-model"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == registry.id  # same canonical model, not a new one
    assert len(data["routes"]) == 2
    assert {r["provider_id"] for r in data["routes"]} == {provider1.id, provider2.id}


def test_persist_existing_route_is_idempotent(client: TestClient, db: Session) -> None:
    """Persisting an already-routed (provider, identifier) returns the owning model unchanged."""
    provider = _local_provider(db)

    registry = ModelRegistry(
        slug="already-here",
        display_name="Already Here",
        original_identifier="already-here",
    )
    db.add(registry)
    db.flush()
    route = ModelRoute(
        model_registry_id=registry.id,
        provider_id=provider.id,
        model_identifier="already-here",
    )
    db.add(route)
    db.flush()
    registry.active_route_id = route.id
    db.commit()
    db.refresh(registry)

    response = client.post(
        f"/api/providers/{provider.id}/models/persist",
        json={"model_identifier": "already-here"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == registry.id
    assert len(data["routes"]) == 1
