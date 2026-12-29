"""Router & service tests for /api/image-gen and unified provider capability filtering."""

import io
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from src.core.persistence.enums import ProviderCapability, ProviderType
from src.core.persistence.models.provider import Provider
from src.image_gen.dependencies import get_image_gen_service
from src.image_gen.schemas import ImageModelInfo
from src.image_gen.service import ImageGenService
from src.main import app
from src.provider.image.adapters.base import RawImageResult


def _png_bytes(width: int = 32, height: int = 24) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(20, 40, 60)).save(buf, format="PNG")
    return buf.getvalue()


class _FakeProviderReader:
    def __init__(self, providers: list[Provider]) -> None:
        self._providers = providers

    def find_by_id(self, entity_id: str) -> Provider | None:
        return next((p for p in self._providers if p.id == entity_id), None)

    def find_all(self) -> list[Provider]:
        return list(self._providers)


class _FakeAdapter:
    def __init__(self, provider: Provider, *, configured: bool = True) -> None:
        self.provider_id = provider.id
        self.provider_name = provider.name
        self.env_var_name = provider.get_env_var_name_for(ProviderCapability.IMAGE)
        self.base_url = provider.get_base_url_for(ProviderCapability.IMAGE)
        self._configured = configured

    @property
    def default_model(self) -> str | None:
        return "configured-default-model"

    def is_configured(self) -> bool:
        return self._configured

    def list_models(self) -> list[ImageModelInfo]:
        return [ImageModelInfo(id="FLUX.2-klein-4B", name="FLUX.2-klein-4B", model_type="FLUX")]

    def txt2img(self, req: object) -> RawImageResult:
        return RawImageResult(images=[_png_bytes(32, 24)], info={"seed": 99}, seeds=[99])

    def img2img(self, req: object) -> RawImageResult:
        return RawImageResult(images=[_png_bytes(24, 32)], info={"seed": 7}, seeds=[7])


@pytest.fixture
def image_client(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
    arliai = Provider(
        id="prov-arliai",
        name="Arli AI",
        provider_type=ProviderType.ARLIAI,
        enabled=True,
        capabilities=[ProviderCapability.TEXT.value, ProviderCapability.IMAGE.value],
    )
    text_only = Provider(
        id="prov-openai",
        name="OpenAI",
        provider_type=ProviderType.OPENAI,
        enabled=True,
        capabilities=[ProviderCapability.TEXT.value],
    )
    svc = ImageGenService(
        _FakeProviderReader([text_only, arliai]),
        adapter_factory=lambda p: _FakeAdapter(p),
    )
    app.dependency_overrides[get_image_gen_service] = lambda: svc
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_image_gen_service, None)


def test_list_image_providers_and_models(image_client: TestClient) -> None:
    provs = image_client.get("/api/image-gen/providers")
    assert provs.status_code == 200
    items = provs.json()["items"]
    assert [p["id"] for p in items] == ["prov-arliai"]
    assert items[0]["env_var_name"] == "ARLI_IMG_API_KEY"
    assert items[0]["api_key_configured"] is True
    assert items[0]["supported"] is True

    models = image_client.get("/api/image-gen/models")
    assert models.status_code == 200
    assert models.json()["provider_id"] == "prov-arliai"
    assert models.json()["models"][0]["id"] == "FLUX.2-klein-4B"

    # Rejects a text-only provider explicitly requested for image models.
    bad = image_client.get("/api/image-gen/models?provider_id=prov-openai")
    assert bad.status_code == 422


def test_txt2img_save_fetch_history_and_delete(image_client: TestClient) -> None:
    created = image_client.post(
        "/api/image-gen/txt2img",
        json={"model": "FLUX.2-klein-4B", "prompt": "Candlelit library"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["provider_id"] == "prov-arliai"
    img = body["images"][0]
    assert img["width"] == 32
    assert img["height"] == 24
    assert img["seed"] == 99
    assert img["provider_id"] == "prov-arliai"
    assert img["data_base64"] is None
    assert img["url"] == f"/api/image-gen/images/{img['id']}"

    fetched = image_client.get(img["url"])
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == "image/png"
    assert fetched.content.startswith(b"\x89PNG")

    history = image_client.get("/api/image-gen/history")
    assert history.status_code == 200
    assert [item["id"] for item in history.json()["items"]] == [img["id"]]

    deleted = image_client.delete(f"/api/image-gen/images/{img['id']}")
    assert deleted.status_code == 204
    assert image_client.get(img["url"]).status_code == 404
    assert image_client.delete(f"/api/image-gen/images/{img['id']}").status_code == 404


def test_txt2img_ephemeral_returns_base64_without_saving(image_client: TestClient) -> None:
    resp = image_client.post(
        "/api/image-gen/txt2img",
        json={"model": "FLUX.2-klein-4B", "prompt": "Ephemeral", "save": False},
    )
    assert resp.status_code == 201
    img = resp.json()["images"][0]
    assert img["id"] is None
    assert img["url"] is None
    assert img["data_base64"]
    assert image_client.get("/api/image-gen/history").json()["items"] == []


def test_img2img_and_invalid_id(image_client: TestClient) -> None:
    resp = image_client.post(
        "/api/image-gen/img2img",
        json={
            "model": "FLUX.2-klein-4B",
            "prompt": "Repaint as watercolor",
            "init_image_base64": "aW1hZ2U=",
            "denoising_strength": 0.5,
        },
    )
    assert resp.status_code == 201
    img = resp.json()["images"][0]
    assert img["width"] == 24
    assert img["height"] == 32

    assert image_client.get("/api/image-gen/images/../../etc/passwd").status_code == 404
    assert image_client.get("/api/image-gen/images/not-a-hex-id").status_code == 404


def test_omitted_model_uses_configured_default(image_client: TestClient) -> None:
    resp = image_client.post(
        "/api/image-gen/txt2img",
        json={"prompt": "Uses settings default", "save": False},
    )
    assert resp.status_code == 201
    assert resp.json()["model"] == "configured-default-model"
    assert resp.json()["images"][0]["model"] == "configured-default-model"
