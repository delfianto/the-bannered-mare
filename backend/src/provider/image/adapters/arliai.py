"""Arli AI image generation adapter (SD.Next-compatible /v1 endpoints)."""

import base64
import binascii
import json
from typing import Any

import httpx

from src.core.config import settings
from src.core.exceptions import ProviderException, ValidationError
from src.core.logging import get_logger
from src.core.persistence.enums import ProviderCapability
from src.core.persistence.models.provider import Provider
from src.core.utils.provider_http import map_http_error, strip_v1_suffix
from src.image_gen.schemas import (
    ImageGenRequest,
    ImageModelDefaults,
    ImageModelInfo,
    Img2ImgRequest,
)
from src.provider.image.adapters.base import RawImageResult

logger = get_logger(__name__)

_LIST_TIMEOUT = 15.0
_NON_GENERATION_TYPES = frozenset({"caption", "tagger", "upscaler"})


def _strip_data_uri(value: str) -> str:
    """Strip an optional ``data:image/...;base64,`` prefix before forwarding or decoding."""
    if value.startswith("data:") and "," in value:
        return value.split(",", 1)[1]
    return value


def _decode_base64_image(raw: str) -> bytes:
    cleaned = _strip_data_uri(raw.strip())
    try:
        return base64.b64decode(cleaned)
    except (binascii.Error, ValueError) as exc:
        raise ProviderException(
            "Upstream image backend returned invalid base64 image data."
        ) from exc


def _parse_info_and_seeds(
    raw_info: Any, image_count: int
) -> tuple[dict[str, Any] | None, list[int | None]]:
    parsed: dict[str, Any] | None = None
    if isinstance(raw_info, dict):
        parsed = raw_info
    elif isinstance(raw_info, str) and raw_info.strip():
        try:
            loaded = json.loads(raw_info)
            if isinstance(loaded, dict):
                parsed = loaded
        except ValueError:
            parsed = None

    seeds: list[int | None] = [None] * image_count
    if parsed:
        all_seeds = parsed.get("all_seeds")
        if isinstance(all_seeds, list):
            for idx in range(min(image_count, len(all_seeds))):
                val = all_seeds[idx]
                if isinstance(val, int) and not isinstance(val, bool):
                    seeds[idx] = val
        elif isinstance(parsed.get("seed"), int) and not isinstance(parsed.get("seed"), bool):
            seeds = [parsed["seed"]] * image_count
    return parsed, seeds


def _opt_int(val: Any) -> int | None:
    return val if isinstance(val, int) and not isinstance(val, bool) else None


def _opt_float(val: Any) -> float | None:
    return float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None


def _opt_str(val: Any) -> str | None:
    return val if isinstance(val, str) and val else None


def _parse_model_entry(raw: dict[str, Any]) -> ImageModelInfo | None:
    model_name = raw.get("model_name") or raw.get("title")
    if not isinstance(model_name, str) or not model_name:
        return None
    model_type = raw.get("modelType")
    if isinstance(model_type, str) and model_type.lower() in _NON_GENERATION_TYPES:
        return None
    raw_defaults = raw.get("defaults")
    d = raw_defaults if isinstance(raw_defaults, dict) else {}
    title = raw.get("title")
    rec_prompt = raw.get("recommendedPrompt")
    rec_neg_prompt = raw.get("recommendedNegativePrompt")
    return ImageModelInfo(
        id=model_name,
        name=title if isinstance(title, str) else model_name,
        model_type=model_type if isinstance(model_type, str) else None,
        engine=raw.get("engine") if isinstance(raw.get("engine"), str) else None,
        max_steps=_opt_int(raw.get("maxSteps")),
        max_batch_size=_opt_int(raw.get("maxBatchSize")),
        max_cfg_scale=_opt_float(raw.get("maxCfgScale")),
        size_multiple=_opt_int(raw.get("sizeMultiple")),
        supports_img2img=bool(raw.get("supportsImg2Img", True)),
        supports_inpaint=bool(raw.get("supportsInpaint", False)),
        recommended_prompt=rec_prompt if isinstance(rec_prompt, str) else "",
        recommended_negative_prompt=rec_neg_prompt if isinstance(rec_neg_prompt, str) else "",
        defaults=ImageModelDefaults(
            sampler_name=_opt_str(d.get("sampler_name")),
            steps=_opt_int(d.get("steps")),
            cfg_scale=_opt_float(d.get("cfg_scale")),
            width=_opt_int(d.get("width")),
            height=_opt_int(d.get("height")),
            batch_size=_opt_int(d.get("batch_size")),
        ),
    )


def _build_sd_payload(req: ImageGenRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "sd_model_checkpoint": req.model,
        "prompt": req.prompt,
        "width": req.width,
        "height": req.height,
        "batch_size": req.batch_size,
    }
    if req.negative_prompt is not None:
        payload["negative_prompt"] = req.negative_prompt
    if req.steps is not None:
        payload["steps"] = req.steps
    if req.cfg_scale is not None:
        payload["cfg_scale"] = req.cfg_scale
    if req.sampler_name is not None:
        payload["sampler_name"] = req.sampler_name
    if req.seed is not None:
        payload["seed"] = req.seed
    if req.clip_skip is not None:
        payload["clip_skip"] = req.clip_skip
    return payload


class ArliAIImageAdapter:
    """Calls Arli AI's ``/v1/img-models``, ``/v1/txt2img``, and ``/v1/img2img`` APIs."""

    def __init__(self, provider: Provider, *, timeout_seconds: float | None = None) -> None:
        self._provider = provider
        self.provider_id = provider.id
        self.provider_name = provider.name
        self.base_url = provider.get_base_url_for(ProviderCapability.IMAGE).rstrip("/")
        self.env_var_name = provider.get_env_var_name_for(ProviderCapability.IMAGE)
        self.timeout_seconds = timeout_seconds or settings.image_gen.timeout_seconds

    @property
    def default_model(self) -> str | None:
        return settings.image_gen.arliai_default_model or None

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
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def list_models(self) -> list[ImageModelInfo]:
        root = strip_v1_suffix(self.base_url)
        headers = self._headers()
        try:
            with httpx.Client(timeout=_LIST_TIMEOUT) as client:
                resp = client.get(f"{root}/v1/img-models", headers=headers)
                resp.raise_for_status()
                payload = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("arliai_img_models_failed", error=str(exc))
            raise ProviderException("Could not reach Arli AI image backend.") from exc

        if not isinstance(payload, list):
            return []
        parsed = (_parse_model_entry(item) for item in payload if isinstance(item, dict))
        return [item for item in parsed if item is not None]

    def _post_generation(self, endpoint: str, payload: dict[str, Any]) -> RawImageResult:
        root = strip_v1_suffix(self.base_url)
        headers = self._headers()
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(f"{root}/v1/{endpoint}", headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            map_http_error(exc)
        except httpx.HTTPError as exc:
            logger.warning("arliai_img_gen_failed", endpoint=endpoint, error=str(exc))
            raise ProviderException("Could not reach Arli AI image backend.") from exc

        raw_images = data.get("images") if isinstance(data, dict) else None
        if not isinstance(raw_images, list) or not raw_images:
            raise ProviderException("Arli AI image backend returned no images.")
        decoded = [_decode_base64_image(img) for img in raw_images if isinstance(img, str)]
        if not decoded:
            raise ProviderException("Arli AI image backend returned no decodable images.")
        info, seeds = _parse_info_and_seeds(
            data.get("info") if isinstance(data, dict) else None, len(decoded)
        )
        return RawImageResult(images=decoded, info=info, seeds=seeds)

    def txt2img(self, req: ImageGenRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No Arli AI image model specified or configured.")
        return self._post_generation("txt2img", _build_sd_payload(req))

    def img2img(self, req: Img2ImgRequest) -> RawImageResult:
        if not req.model:
            raise ValidationError("No Arli AI image model specified or configured.")
        payload = _build_sd_payload(req)
        payload["init_images"] = [_strip_data_uri(req.init_image_base64.strip())]
        payload["denoising_strength"] = req.denoising_strength
        if req.mask_base64 is not None:
            payload["mask"] = _strip_data_uri(req.mask_base64.strip())
        return self._post_generation("img2img", payload)
