"""API tests for the canonical-model (registry), route, archetype, and parameter-doc endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from src.model import ModelRegistry, ModelRoute
from src.provider import Provider, ProviderType


def _lmstudio_provider(db: Session, name: str = "LM Studio") -> Provider:
    provider = Provider(name=name, provider_type=ProviderType.LMSTUDIO)
    db.add(provider)
    db.commit()
    db.refresh(provider)
    return provider


def _seed_registry(
    db: Session,
    provider: Provider,
    *,
    slug: str,
    display_name: str,
    identifier: str,
) -> ModelRegistry:
    registry = ModelRegistry(
        slug=slug,
        display_name=display_name,
        original_identifier=identifier,
    )
    db.add(registry)
    db.flush()
    route = ModelRoute(
        model_registry_id=registry.id,
        provider_id=provider.id,
        model_identifier=identifier,
    )
    db.add(route)
    db.flush()
    registry.active_route_id = route.id
    db.commit()
    db.refresh(registry)
    return registry


def test_parameter_docs_and_archetypes_endpoints(client: TestClient) -> None:
    docs = client.get("/api/models/parameter-docs")
    assert docs.status_code == 200
    assert "temperature" in docs.json()

    archetypes = client.get("/api/models/archetypes")
    assert archetypes.status_code == 200
    ids = {a["archetype_id"] for a in archetypes.json()}
    assert {"anthropic/adaptive-no-sampling", "openai/chat", "generic/chat"}.issubset(ids)


def test_list_models_embeds_routes_and_resolved_capabilities(
    client: TestClient, db_session: Session
) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(
        db_session, provider, slug="gpt-4", display_name="GPT-4", identifier="gpt-4"
    )

    response = client.get("/api/models")

    assert response.status_code == 200
    data = response.json()
    assert data["meta"]["total"] == 1
    item = data["items"][0]
    assert item["id"] == model.id
    assert item["slug"] == "gpt-4"
    assert item["active_route_id"] == model.active_route_id
    assert len(item["routes"]) == 1
    assert item["routes"][0]["model_identifier"] == "gpt-4"
    assert item["routes"][0]["upstream_available"] is True
    assert item["resolved_capabilities"]["archetype"] == "openai/chat"
    assert item["provider_enabled"] is True
    assert "parameters" not in item
    assert "template_id" not in item


def test_get_model_includes_full_capabilities(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(
        db_session,
        provider,
        slug="claude-opus-4-8",
        display_name="Claude Opus 4.8",
        identifier="claude-opus-4-8",
    )

    response = client.get(f"/api/models/{model.id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == model.id
    assert data["resolved_capabilities"]["archetype"] == "anthropic/adaptive-no-sampling"
    assert "parameters" in data
    assert "capabilities" in data
    assert data["routes"][0]["model_identifier"] == "claude-opus-4-8"


def test_get_model_not_found(client: TestClient) -> None:
    assert client.get("/api/models/does-not-exist").status_code == 404


def test_create_model_auto_enriches_capabilities_from_discovery(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    from src.provider.schemas import DiscoveredModel
    from src.provider.text.model_service import ProviderModelService

    provider = _lmstudio_provider(db_session)
    discovered = DiscoveredModel(
        identifier="custom-rp-model",
        display_name="Custom RP Model",
        state="loaded",
        max_context_length=131072,
        max_output_tokens=16384,
        supports_vision=True,
        supports_reasoning=True,
        supports_tools=False,
        metadata_source="openrouter",
    )
    monkeypatch.setattr(
        ProviderModelService,
        "get_discovered_model",
        lambda self, provider_id, identifier: discovered,
    )

    resp = client.post(
        "/api/models",
        json={
            "display_name": "Custom RP Model",
            "routes": [{"provider_id": provider.id, "model_identifier": "custom-rp-model"}],
        },
    )
    assert resp.status_code == 201
    caps = resp.json()["capabilities"]
    assert caps["context_window"] == 131072
    assert caps["max_output_tokens"] == 16384
    assert caps["supports_vision"] is True
    assert caps["reasoning_mode"] == "optional"
    assert caps["supports_function_calling"] is False
    assert caps["metadata_source"] == "openrouter"


def test_list_models_with_name_filter(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    _seed_registry(db_session, provider, slug="gpt-4", display_name="GPT-4", identifier="gpt-4")
    _seed_registry(
        db_session, provider, slug="gpt-35", display_name="GPT-3.5", identifier="gpt-3.5"
    )
    _seed_registry(db_session, provider, slug="claude", display_name="Claude", identifier="claude")

    response = client.get("/api/models?name__ilike=gpt")
    assert response.status_code == 200
    data = response.json()
    assert data["meta"]["total"] == 2
    assert {m["display_name"] for m in data["items"]} == {"GPT-4", "GPT-3.5"}


def test_create_model_attaches_route_and_derives_slug(
    client: TestClient, db_session: Session
) -> None:
    provider = _lmstudio_provider(db_session)

    response = client.post(
        "/api/models",
        json={
            "display_name": "Local Llama",
            "routes": [{"provider_id": provider.id, "model_identifier": "meta/llama-3.3-70b:free"}],
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["slug"] == "llama-3.3-70b"
    assert data["original_identifier"] == "meta/llama-3.3-70b:free"
    assert len(data["routes"]) == 1
    assert data["active_route_id"] == data["routes"][0]["id"]
    assert data["provider_enabled"] is True


def test_create_model_duplicate_slug_conflict(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    _seed_registry(db_session, provider, slug="taken", display_name="Taken", identifier="taken")

    response = client.post(
        "/api/models",
        json={
            "display_name": "Dup",
            "slug": "taken",
            "routes": [{"provider_id": provider.id, "model_identifier": "dup-id"}],
        },
    )

    assert response.status_code == 409


def test_add_route_endpoint(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(db_session, provider, slug="m", display_name="M", identifier="m-id")
    provider2 = _lmstudio_provider(db_session, name="LM Studio 2")

    response = client.post(
        f"/api/models/{model.id}/routes",
        json={"provider_id": provider2.id, "model_identifier": "m-id-alt"},
    )

    assert response.status_code == 201
    data = response.json()
    assert len(data["routes"]) == 2
    assert data["active_route_id"] == model.active_route_id


def test_delete_route_endpoint_repoints_active(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(db_session, provider, slug="m", display_name="M", identifier="m-id")
    first_route_id = model.active_route_id
    provider2 = _lmstudio_provider(db_session, name="LM Studio 2")

    add = client.post(
        f"/api/models/{model.id}/routes",
        json={"provider_id": provider2.id, "model_identifier": "m-id-alt"},
    )
    second_route_id = next(r["id"] for r in add.json()["routes"] if r["id"] != first_route_id)

    response = client.delete(f"/api/models/{model.id}/routes/{first_route_id}")

    assert response.status_code == 200
    data = response.json()
    assert len(data["routes"]) == 1
    assert data["active_route_id"] == second_route_id


def test_set_active_route_endpoint(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(db_session, provider, slug="m", display_name="M", identifier="m-id")
    first_route_id = model.active_route_id
    provider2 = _lmstudio_provider(db_session, name="LM Studio 2")

    add = client.post(
        f"/api/models/{model.id}/routes",
        json={"provider_id": provider2.id, "model_identifier": "m-id-alt"},
    )
    second_route_id = next(r["id"] for r in add.json()["routes"] if r["id"] != first_route_id)

    response = client.put(
        f"/api/models/{model.id}/active-route", json={"route_id": second_route_id}
    )

    assert response.status_code == 200
    assert response.json()["active_route_id"] == second_route_id


def test_update_flags_endpoint(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(db_session, provider, slug="m", display_name="M", identifier="m-id")

    response = client.patch(f"/api/models/{model.id}/flags", json={"enabled": False})
    assert response.status_code == 200
    assert response.json()["enabled"] is False


def test_delete_model_endpoint(client: TestClient, db_session: Session) -> None:
    provider = _lmstudio_provider(db_session)
    model = _seed_registry(db_session, provider, slug="m", display_name="M", identifier="m-id")

    response = client.delete(f"/api/models/{model.id}")
    assert response.status_code == 204
    assert client.get(f"/api/models/{model.id}").status_code == 404
