"""Google Gemini (Nano Banana) image generation adapter via generateContent."""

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
_ASPECT_RATIOS: tuple[tuple[str, float], ...] = (
    ("1:1", 1.0),
    ("3:4", 3 / 4),
    ("4:3", 4 / 3),
    ("2:3", 2 / 3),
    ("3:2", 3 / 2),
    ("9:16", 9 / 16),
    ("16:9", 16 / 9),
)
_MIME_BY_FORMAT: dict[str, str] = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}


def _strip_data_uri(value: str) -> tuple[str, str | None]:
    """Return ``(raw_base64, mime_type_if_present)`` from a raw or data-URI string."""
    cleaned = value.strip()
    if cleaned.startswith("data:") and "," in cleaned:
        header, payload = cleaned.split(",", 1)
        mime = header[5:].split(";", 1)[0].strip() or None
        return payload, mime
    return cleaned, None


def _decode_input_image(value: str) -> tuple[str, str]:
    raw_b64, uri_mime = _strip_data_uri(value)
    try:
        raw_bytes = base64.b64decode(raw_b64)
    except (binascii.Error, ValueError) as exc:
        raise ValidationError("Invalid base64 input image.") from exc
    if uri_mime:
        return raw_b64, uri_mime
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "PNG").upper()
            return raw_b64, _MIME_BY_FORMAT.get(fmt, "image/png")
    except Exception:
        return raw_b64, "image/png"


def _nearest_aspect_ratio(width: int, height: int) -> str:
    ratio = width / max(height, 1)
    return min(_ASPECT_RATIOS, key=lambda item: abs(item[1] - ratio))[0]


def _inline_image_bytes(part: object) -> bytes | None:
    if not isinstance(part, dict):
        return None
    inline = part.get("inlineData") or part.get("inline_data")
    if not isinstance(inline, dict):
        return None
    raw_b64 = inline.get("data")
    if isinstance(raw_b64, str) and raw_b64:
        return base64.b64decode(raw_b64)
    return None


def _extract_images(data: dict[str, Any]) -> list[bytes]:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        feedback = data.get("promptFeedback")
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            raise ProviderException(f"Gemini blocked image generation: {feedback['blockReason']}.")
        raise ProviderException("Gemini returned no image candidates.")

    first = candidates[0]
    if not isinstance(first, dict):
        raise ProviderException("Gemini returned an invalid image candidate.")
    content = first.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    images = (
        [raw for part in parts if (raw := _inline_image_bytes(part)) is not None]
        if isinstance(parts, list)
        else []
    )
    if not images:
        finish = first.get("finishReason")
        if isinstance(finish, str) and finish and finish != "STOP":
            raise ProviderException(f"Gemini returned no image (finishReason={finish}).")
        raise ProviderException("Gemini returned no image data.")
    return images


class GeminiImageAdapter:
    """Calls Gemini native image models (Nano Banana family) via ``generateContent``."""

    def __init__(self, provider: Provider, *, timeout_seconds: float | None = None) -> None:
        self._provider = provider
        self.provider_id = provider.id
        self.provider_name = provider.name
        self.base_url = provider.get_base_url_for(ProviderCapability.IMAGE).rstrip("/")
        self.env_var_name = provider.get_env_var_name_for(ProviderCapability.IMAGE)
        self.timeout_seconds = timeout_seconds or settings.image_gen.timeout_seconds

    @property
    def default_model(self) -> str | None:
        return settings.image_gen.google_default_model or None

    def is_configured(self) -> bool:
        return self._provider.has_api_key_for(ProviderCapability.IMAGE)

    def _headers(self) -> dict[str, str]:
        api_key = self._provider.get_api_key_for(ProviderCapability.IMAGE)
        if not api_key:
            raise ValidationError(
                f"Provider '{self.provider_name}' requires the "
                f"{self.env_var_name} environment variable for image generation."
            )
        return {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }

    def list_models(self) -> list[ImageModelInfo]:
        headers = self._headers()
        try:
            with httpx.Client(timeout=_LIST_TIMEOUT) as client:
                resp = client.get(
                    f"{self.base_url}/v1beta/models",
                    params={"pageSize": 200},
                    headers=headers,
                )
                resp.raise_for_status()
                payload = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("gemini_img_models_failed", error=str(exc))
            raise ProviderException("Could not reach Google Gemini image backend.") from exc

        raw_models = payload.get("models", []) if isinstance(payload, dict) else []
        stable: list[ImageModelInfo] = []
        previews: list[ImageModelInfo] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            methods = entry.get("supportedGenerationMethods")
            if not isinstance(name, str) or not isinstance(methods, list):
                continue
            if "generateContent" not in methods:
                continue
            model_id = name.removeprefix("models/")
            low = model_id.lower()
            if "image" not in low and "banana" not in low:
                continue
            display = entry.get("displayName")
            info = ImageModelInfo(
                id=model_id,
                name=display if isinstance(display, str) and display else model_id,
                model_type="gemini-image",
                engine="gemini",
                supports_img2img=True,
                supports_inpaint=False,
            )
            if "preview" in low:
                previews.append(info)
            else:
                stable.append(info)

        # Prefer stable releases and hide preview aliases when stable models exist.
        models = stable or previews
        default_id = self.default_model
        if default_id:
            models.sort(key=lambda m: (m.id != default_id, m.id))
        return models

    def _build_payload(
        self,
        req: ImageGenRequest,
        *,
        extra_parts: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        parts: list[dict[str, Any]] = [{"text": req.prompt}]
        if extra_parts:
            parts.extend(extra_parts)

        image_config: dict[str, Any] = {
            "aspectRatio": req.aspect_ratio or _nearest_aspect_ratio(req.width, req.height)
        }
        if req.image_size:
            image_config["imageSize"] = req.image_size

        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": image_config,
            },
        }

    def _generate(
        self,
        model: str,
        payload: dict[str, Any],
        count: int,
    ) -> RawImageResult:
        headers = self._headers()
        url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        all_images: list[bytes] = []
        last_usage: dict[str, Any] | None = None

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                for _ in range(max(1, count)):
                    resp = client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    if not isinstance(data, dict):
                        raise ProviderException("Gemini returned an unexpected response payload.")
                    all_images.extend(_extract_images(data))
                    usage = data.get("usageMetadata")
                    if isinstance(usage, dict):
                        last_usage = usage
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("gemini_img_gen_failed", model=model, error=str(exc))
            raise ProviderException("Could not reach Google Gemini image backend.") from exc

        return RawImageResult(
            images=all_images,
            info={"usageMetadata": last_usage} if last_usage else None,
            seeds=[None] * len(all_images),
        )

    def txt2img(self, req: ImageGenRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No Gemini image model specified or configured.")
        return self._generate(req.model, self._build_payload(req), req.batch_size)

    def img2img(self, req: Img2ImgRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No Gemini image model specified or configured.")
        raw_b64, mime = _decode_input_image(req.init_image_base64)
        extra_parts = [{"inlineData": {"mimeType": mime, "data": raw_b64}}]
        return self._generate(
            req.model,
            self._build_payload(req, extra_parts=extra_parts),
            req.batch_size,
        )
