"""OpenAI GPT Image generation adapter (/v1/images/generations & /v1/images/edits)."""

import base64
import binascii
import io
from typing import Any

import httpx
from PIL import Image

from src.core.config import settings
from src.core.exceptions import ProviderException, ValidationError
from src.core.logging import get_logger
from src.core.persistence.enums import ProviderCapability
from src.core.persistence.models.provider import Provider
from src.core.utils.provider_http import map_http_error
from src.image_gen.schemas import ImageGenRequest, ImageModelInfo, Img2ImgRequest
from src.provider.image.adapters.base import RawImageResult

logger = get_logger(__name__)

_LIST_TIMEOUT = 15.0
_RETIRED_OPENAI_IMAGE_IDS = frozenset({"dall-e-2", "dall-e-3", "gpt-image-1", "gpt-image-1.5"})
_EXT_BY_FORMAT: dict[str, tuple[str, str]] = {
    "PNG": ("png", "image/png"),
    "JPEG": ("jpg", "image/jpeg"),
    "WEBP": ("webp", "image/webp"),
    "GIF": ("gif", "image/gif"),
}


def _strip_data_uri(value: str) -> str:
    cleaned = value.strip()
    if cleaned.startswith("data:") and "," in cleaned:
        return cleaned.split(",", 1)[1]
    return cleaned


def _decode_upload(value: str, fallback_name: str) -> tuple[str, bytes, str]:
    try:
        raw_bytes = base64.b64decode(_strip_data_uri(value))
    except (binascii.Error, ValueError) as exc:
        raise ValidationError("Invalid base64 input image.") from exc
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "PNG").upper()
            ext, mime = _EXT_BY_FORMAT.get(fmt, ("png", "image/png"))
            return f"{fallback_name}.{ext}", raw_bytes, mime
    except Exception:
        return f"{fallback_name}.png", raw_bytes, "image/png"


def _extract_images(data: dict[str, Any]) -> list[bytes]:
    raw_items = data.get("data")
    if not isinstance(raw_items, list) or not raw_items:
        raise ProviderException("OpenAI image backend returned no images.")
    images: list[bytes] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if isinstance(b64, str) and b64:
            images.append(base64.b64decode(b64))
    if not images:
        raise ProviderException("OpenAI image backend returned no base64 image data.")
    return images


class OpenAIImageAdapter:
    """Calls OpenAI's GPT Image endpoints (never passes deprecated ``response_format``)."""

    def __init__(self, provider: Provider, *, timeout_seconds: float | None = None) -> None:
        self._provider = provider
        self.provider_id = provider.id
        self.provider_name = provider.name
        self.base_url = provider.get_base_url_for(ProviderCapability.IMAGE).rstrip("/")
        self.env_var_name = provider.get_env_var_name_for(ProviderCapability.IMAGE)
        self.timeout_seconds = timeout_seconds or settings.image_gen.timeout_seconds

    @property
    def default_model(self) -> str | None:
        return settings.image_gen.openai_default_model or None

    def is_configured(self) -> bool:
        return self._provider.has_api_key_for(ProviderCapability.IMAGE)

    def _auth_header(self) -> dict[str, str]:
        api_key = self._provider.get_api_key_for(ProviderCapability.IMAGE)
        if not api_key:
            raise ValidationError(
                f"Provider '{self.provider_name}' requires the "
                f"{self.env_var_name} environment variable for image generation."
            )
        return {"Authorization": f"Bearer {api_key}"}

    def list_models(self) -> list[ImageModelInfo]:
        headers = self._auth_header()
        try:
            with httpx.Client(timeout=_LIST_TIMEOUT) as client:
                resp = client.get(f"{self.base_url}/models", headers=headers)
                resp.raise_for_status()
                payload = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("openai_img_models_failed", error=str(exc))
            raise ProviderException("Could not reach OpenAI image backend.") from exc

        raw_models = payload.get("data", []) if isinstance(payload, dict) else []
        models: list[ImageModelInfo] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            model_id = entry.get("id")
            if not isinstance(model_id, str) or not model_id:
                continue
            low = model_id.lower()
            if not low.startswith("gpt-image-") or low in _RETIRED_OPENAI_IMAGE_IDS:
                continue
            models.append(
                ImageModelInfo(
                    id=model_id,
                    name=model_id,
                    model_type="gpt-image",
                    engine="openai",
                    max_batch_size=10,
                    supports_img2img=True,
                    supports_inpaint=True,
                )
            )
        default_id = self.default_model
        if default_id:
            models.sort(key=lambda m: (m.id != default_id, m.id))
        return models

    def txt2img(self, req: ImageGenRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No OpenAI image model specified or configured.")
        headers = {**self._auth_header(), "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": req.model,
            "prompt": req.prompt,
            "size": f"{req.width}x{req.height}",
            "n": req.batch_size,
        }
        if req.quality is not None:
            payload["quality"] = req.quality
        if req.output_format is not None:
            payload["output_format"] = req.output_format
        if req.background is not None:
            payload["background"] = req.background
        if req.moderation is not None:
            payload["moderation"] = req.moderation

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    f"{self.base_url}/images/generations",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("openai_img_gen_failed", model=req.model, error=str(exc))
            raise ProviderException("Could not reach OpenAI image backend.") from exc

        if not isinstance(data, dict):
            raise ProviderException("OpenAI image backend returned an unexpected response payload.")
        images = _extract_images(data)
        usage = data.get("usage")
        return RawImageResult(
            images=images,
            info={"usage": usage} if isinstance(usage, dict) else None,
            seeds=[None] * len(images),
        )

    def img2img(self, req: Img2ImgRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No OpenAI image model specified or configured.")
        headers = self._auth_header()
        form_data: dict[str, str] = {
            "model": req.model,
            "prompt": req.prompt,
            "size": f"{req.width}x{req.height}",
            "n": str(req.batch_size),
        }
        if req.quality is not None:
            form_data["quality"] = req.quality
        if req.output_format is not None:
            form_data["output_format"] = req.output_format
        if req.background is not None:
            form_data["background"] = req.background
        if req.moderation is not None:
            form_data["moderation"] = req.moderation

        files: dict[str, tuple[str, bytes, str]] = {
            "image": _decode_upload(req.init_image_base64, "image")
        }
        if req.mask_base64 is not None:
            files["mask"] = _decode_upload(req.mask_base64, "mask")

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    f"{self.base_url}/images/edits",
                    headers=headers,
                    data=form_data,
                    files=files,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("openai_img_edit_failed", model=req.model, error=str(exc))
            raise ProviderException("Could not reach OpenAI image backend.") from exc

        if not isinstance(data, dict):
            raise ProviderException("OpenAI image backend returned an unexpected response payload.")
        images = _extract_images(data)
        usage = data.get("usage")
        return RawImageResult(
            images=images,
            info={"usage": usage} if isinstance(usage, dict) else None,
            seeds=[None] * len(images),
        )
