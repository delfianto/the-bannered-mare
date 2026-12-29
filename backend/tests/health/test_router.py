"""Tests for the health and catalog readiness API endpoint (BE-07)."""

from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from src.core.persistence import get_db
from src.core.persistence.base_model import utc_now
from src.core.persistence.enums import ProviderType
from src.core.persistence.models import CatalogBootstrapState, PromptTemplate, Provider
from src.main import app


def test_health_check_healthy_db_and_catalog(client: TestClient, db: Session) -> None:
    db.add(Provider(name="OpenAI", provider_type=ProviderType.OPENAI))
    db.add(PromptTemplate(name="Default", system_template="Sys", is_default=True))
    db.add(CatalogBootstrapState(name="catalog", status="ready", error=None, updated_at=utc_now()))
    db.commit()

    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "ok"
    assert data["storage"] == "ok"
    assert data["catalog"] == "ok"


def test_health_check_reports_incomplete_and_failed_catalog(
    client: TestClient, db: Session
) -> None:
    incomplete = client.get("/health")
    assert incomplete.status_code == 503
    assert incomplete.json()["catalog"] == "incomplete"

    db.add(
        CatalogBootstrapState(
            name="catalog",
            status="failed",
            error="seed boom",
            updated_at=utc_now(),
        )
    )
    db.commit()

    failed = client.get("/health")
    assert failed.status_code == 503
    body = failed.json()
    assert body["catalog"] == "failed"
    assert body["catalog_error"] == "seed boom"


def test_health_check_unhealthy_db(client: TestClient) -> None:
    mock_db = Mock()
    mock_db.execute.side_effect = Exception("Connection error")

    app.dependency_overrides[get_db] = lambda: mock_db
    response = client.get("/health")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unhealthy"
    assert data["database"] == "error"
