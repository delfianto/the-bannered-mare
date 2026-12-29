"""Unit tests for Gemini (Nano Banana) and OpenAI (GPT Image) adapters."""

import base64
import io
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from src.core.config import settings
from src.core.exceptions import ProviderException, ValidationError
from src.core.persistence.enums import ProviderCapability, ProviderType
from src.core.persistence.models.provider import Provider
from src.image_gen.schemas import ImageGenRequest, Img2ImgRequest
from src.provider.image.adapters import get_image_adapter, supports_image_generation
from src.provider.image.adapters.gemini import GeminiImageAdapter
from src.provider.image.adapters.openai import OpenAIImageAdapter


def _png_bytes(width: int = 8, height: int = 8) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(30, 60, 90)).save(buf, format="PNG")
    return buf.getvalue()


def _mock_response(json_data: object) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


def _provider(provider_type: ProviderType, name: str) -> Provider:
    return Provider(
        id=f"prov-{provider_type.value}",
        name=name,
        provider_type=provider_type,
        capabilities=[ProviderCapability.TEXT.value, ProviderCapability.IMAGE.value],
    )


def test_registry_registers_google_and_openai() -> None:
    assert supports_image_generation(ProviderType.GOOGLE) is True
    assert supports_image_generation(ProviderType.OPENAI) is True
    assert isinstance(
        get_image_adapter(_provider(ProviderType.GOOGLE, "Google")), GeminiImageAdapter
    )
    assert isinstance(
        get_image_adapter(_provider(ProviderType.OPENAI, "OpenAI")), OpenAIImageAdapter
    )


def test_gemini_list_models_prefers_stable_and_puts_default_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "sk-g")
    monkeypatch.setattr(settings.image_gen, "google_default_model", "gemini-nano-banana-3")
    payload = {
        "models": [
            {
                "name": "models/gemini-3.1-flash-image-preview",
                "displayName": "Nano Banana 2 Preview",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-2.5-flash-image",
                "displayName": "Nano Banana",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-nano-banana-3",
                "displayName": "Nano Banana 3",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.5-flash",
                "displayName": "Gemini 3.5 Flash",
                "supportedGenerationMethods": ["generateContent"],
            },
        ]
    }
    with patch("src.provider.image.adapters.gemini.httpx.Client") as mock_client_cls:
        mock_get = mock_client_cls.return_value.__enter__.return_value.get
        mock_get.return_value = _mock_response(payload)
        models = GeminiImageAdapter(_provider(ProviderType.GOOGLE, "Google")).list_models()

    assert mock_get.call_args.kwargs["headers"]["x-goog-api-key"] == "sk-g"
    assert [m.id for m in models] == ["gemini-nano-banana-3", "gemini-2.5-flash-image"]


def test_gemini_txt2img_and_img2img_payloads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "sk-g")
    b64 = base64.b64encode(_png_bytes()).decode("ascii")
    resp_body = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": b64}}]},
            }
        ],
        "usageMetadata": {"totalTokenCount": 120},
    }
    adapter = GeminiImageAdapter(_provider(ProviderType.GOOGLE, "Google"))

    with patch("src.provider.image.adapters.gemini.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response(resp_body)
        res = adapter.txt2img(
            ImageGenRequest(
                model="gemini-nano-banana-3",
                prompt="Snowy mountain shrine",
                width=1280,
                height=720,
                image_size="2K",
            )
        )

    assert mock_post.call_args.args[0].endswith(
        "/v1beta/models/gemini-nano-banana-3:generateContent"
    )
    sent = mock_post.call_args.kwargs["json"]
    assert sent["generationConfig"]["responseModalities"] == ["IMAGE"]
    assert sent["generationConfig"]["imageConfig"] == {"aspectRatio": "16:9", "imageSize": "2K"}
    assert len(res.images) == 1

    with patch("src.provider.image.adapters.gemini.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response(resp_body)
        adapter.img2img(
            Img2ImgRequest(
                model="gemini-nano-banana-3",
                prompt="Make it dusk",
                init_image_base64=f"data:image/png;base64,{b64}",
            )
        )
    parts = mock_post.call_args.kwargs["json"]["contents"][0]["parts"]
    assert parts[1] == {"inlineData": {"mimeType": "image/png", "data": b64}}


def test_gemini_blocked_response_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "sk-g")
    adapter = GeminiImageAdapter(_provider(ProviderType.GOOGLE, "Google"))
    with patch("src.provider.image.adapters.gemini.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response({"promptFeedback": {"blockReason": "SAFETY"}})
        with pytest.raises(ProviderException, match="SAFETY"):
            adapter.txt2img(ImageGenRequest(model="gemini-nano-banana-3", prompt="x"))


def test_openai_list_models_excludes_retired(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-o")
    monkeypatch.setattr(settings.image_gen, "openai_default_model", "gpt-image-2.6-sunburst")
    payload = {
        "data": [
            {"id": "dall-e-3"},
            {"id": "gpt-image-1"},
            {"id": "gpt-image-1.5"},
            {"id": "gpt-image-2.6-flare"},
            {"id": "gpt-image-2.6-sunburst"},
            {"id": "gpt-5.6"},
        ]
    }
    with patch("src.provider.image.adapters.openai.httpx.Client") as mock_client_cls:
        mock_get = mock_client_cls.return_value.__enter__.return_value.get
        mock_get.return_value = _mock_response(payload)
        models = OpenAIImageAdapter(_provider(ProviderType.OPENAI, "OpenAI")).list_models()

    assert [m.id for m in models] == ["gpt-image-2.6-sunburst", "gpt-image-2.6-flare"]


def test_openai_txt2img_omits_response_format_and_edits_multipart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-o")
    b64 = base64.b64encode(_png_bytes()).decode("ascii")
    adapter = OpenAIImageAdapter(_provider(ProviderType.OPENAI, "OpenAI"))

    with patch("src.provider.image.adapters.openai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response({"data": [{"b64_json": b64}]})
        res = adapter.txt2img(
            ImageGenRequest(
                model="gpt-image-2.6-sunburst",
                prompt="Alchemy workshop",
                width=1536,
                height=1024,
                quality="high",
                output_format="webp",
                background="transparent",
            )
        )

    assert mock_post.call_args.args[0].endswith("/images/generations")
    sent = mock_post.call_args.kwargs["json"]
    assert "response_format" not in sent
    assert sent == {
        "model": "gpt-image-2.6-sunburst",
        "prompt": "Alchemy workshop",
        "size": "1536x1024",
        "n": 1,
        "quality": "high",
        "output_format": "webp",
        "background": "transparent",
    }
    assert len(res.images) == 1

    with patch("src.provider.image.adapters.openai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response({"data": [{"b64_json": b64}]})
        adapter.img2img(
            Img2ImgRequest(
                model="gpt-image-2.6-sunburst",
                prompt="Add warm sunlight",
                init_image_base64=b64,
                mask_base64=b64,
            )
        )
    assert mock_post.call_args.args[0].endswith("/images/edits")
    assert set(mock_post.call_args.kwargs["files"].keys()) == {"image", "mask"}


def test_openai_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    adapter = OpenAIImageAdapter(_provider(ProviderType.OPENAI, "OpenAI"))
    assert adapter.is_configured() is False
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        adapter.list_models()
