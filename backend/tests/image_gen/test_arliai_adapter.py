"""Unit tests for the Arli AI image generation adapter."""

import base64
import io
import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image
from src.core.exceptions import ProviderException, ValidationError
from src.core.persistence.enums import ProviderCapability, ProviderType
from src.core.persistence.models.provider import Provider
from src.image_gen.schemas import ImageGenRequest, Img2ImgRequest
from src.provider.image.adapters import get_image_adapter, supports_image_generation
from src.provider.image.adapters.arliai import ArliAIImageAdapter


def _arliai_provider() -> Provider:
    return Provider(
        id="prov-arliai",
        name="Arli AI",
        provider_type=ProviderType.ARLIAI,
        capabilities=[ProviderCapability.TEXT.value, ProviderCapability.IMAGE.value],
    )


def _png_bytes(width: int = 8, height: int = 8) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(120, 90, 60)).save(buf, format="PNG")
    return buf.getvalue()


def _mock_response(json_data: object) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


def test_registry_supports_arliai() -> None:
    assert supports_image_generation(ProviderType.ARLIAI) is True
    assert supports_image_generation(ProviderType.ANTHROPIC) is False
    adapter = get_image_adapter(_arliai_provider())
    assert isinstance(adapter, ArliAIImageAdapter)
    assert adapter.env_var_name == "ARLI_IMG_API_KEY"
    assert adapter.provider_id == "prov-arliai"


def test_list_models_filters_utility_types_and_parses_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
    payload = [
        {
            "title": "Clip-ViT-L-Patch14",
            "model_name": "Clip-ViT-L-Patch14",
            "modelType": "caption",
            "engine": "sdnext",
        },
        {
            "title": "WD EVA02-Large Tagger v3",
            "model_name": "WD EVA02-Large Tagger v3",
            "modelType": "tagger",
            "engine": "sdnext",
        },
        {
            "title": "FLUX.2-klein-4B",
            "model_name": "FLUX.2-klein-4B",
            "modelType": "FLUX",
            "engine": "sdnext",
            "maxSteps": 40,
            "maxBatchSize": 0,
            "maxCfgScale": 20,
            "sizeMultiple": 1,
            "supportsImg2Img": True,
            "supportsInpaint": True,
            "recommendedPrompt": "",
            "recommendedNegativePrompt": "blurry",
            "defaults": {"sampler_name": "Euler a", "steps": 4, "cfg_scale": 1},
        },
    ]

    with patch("src.provider.image.adapters.arliai.httpx.Client") as mock_client_cls:
        mock_get = mock_client_cls.return_value.__enter__.return_value.get
        mock_get.return_value = _mock_response(payload)
        models = ArliAIImageAdapter(_arliai_provider()).list_models()

    assert mock_get.call_args.args == ("https://api.arliai.com/v1/img-models",)
    assert mock_get.call_args.kwargs == {
        "headers": {"Authorization": "Bearer sk-img", "Content-Type": "application/json"}
    }
    assert len(models) == 1
    m = models[0]
    assert m.id == "FLUX.2-klein-4B"
    assert m.model_type == "FLUX"
    assert m.max_steps == 40
    assert m.recommended_negative_prompt == "blurry"
    assert m.defaults.sampler_name == "Euler a"
    assert m.defaults.steps == 4
    assert m.defaults.cfg_scale == 1.0


def test_list_models_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARLI_IMG_API_KEY", raising=False)
    adapter = ArliAIImageAdapter(_arliai_provider())
    assert adapter.is_configured() is False
    with pytest.raises(ValidationError, match="ARLI_IMG_API_KEY"):
        adapter.list_models()


def test_txt2img_builds_sd_payload_and_decodes_images(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
    b64 = base64.b64encode(_png_bytes(16, 16)).decode("ascii")
    resp_body = {
        "images": [f"data:image/png;base64,{b64}"],
        "info": json.dumps({"seed": 42, "all_seeds": [42]}),
    }

    with patch("src.provider.image.adapters.arliai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response(resp_body)
        res = ArliAIImageAdapter(_arliai_provider()).txt2img(
            ImageGenRequest(
                model="FLUX.2-klein-4B",
                prompt="A cozy medieval tavern hearth",
                negative_prompt="blurry",
                width=768,
                height=512,
                steps=4,
                cfg_scale=1.0,
                seed=42,
            )
        )

    assert mock_post.call_args.args == ("https://api.arliai.com/v1/txt2img",)
    sent = mock_post.call_args.kwargs["json"]
    assert sent == {
        "sd_model_checkpoint": "FLUX.2-klein-4B",
        "prompt": "A cozy medieval tavern hearth",
        "negative_prompt": "blurry",
        "width": 768,
        "height": 512,
        "steps": 4,
        "cfg_scale": 1.0,
        "seed": 42,
        "batch_size": 1,
    }
    assert len(res.images) == 1
    assert res.seeds == [42]
    assert res.info == {"seed": 42, "all_seeds": [42]}


def test_img2img_strips_data_uri_prefixes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
    raw_b64 = base64.b64encode(_png_bytes()).decode("ascii")

    with patch("src.provider.image.adapters.arliai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response({"images": [raw_b64]})
        ArliAIImageAdapter(_arliai_provider()).img2img(
            Img2ImgRequest(
                model="SDXL-aamXLAnimeMix_v10",
                prompt="Oil painting",
                init_image_base64=f"data:image/png;base64,{raw_b64}",
                mask_base64=f"data:image/png;base64,{raw_b64}",
                denoising_strength=0.65,
            )
        )

    assert mock_post.call_args.args == ("https://api.arliai.com/v1/img2img",)
    sent = mock_post.call_args.kwargs["json"]
    assert sent["init_images"] == [raw_b64]
    assert sent["mask"] == raw_b64
    assert sent["denoising_strength"] == 0.65


def test_txt2img_handles_empty_or_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
    adapter = ArliAIImageAdapter(_arliai_provider())
    req = ImageGenRequest(model="FLUX.2-klein-4B", prompt="hi")

    with patch("src.provider.image.adapters.arliai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.return_value = _mock_response({"images": []})
        with pytest.raises(ProviderException, match="no images"):
            adapter.txt2img(req)

    with patch("src.provider.image.adapters.arliai.httpx.Client") as mock_client_cls:
        mock_post = mock_client_cls.return_value.__enter__.return_value.post
        mock_post.side_effect = httpx.ConnectError("down")
        with pytest.raises(ProviderException, match="Could not reach"):
            adapter.txt2img(req)
