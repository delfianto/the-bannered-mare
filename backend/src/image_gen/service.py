"""Image generation service: provider resolution, orchestration, and disk persistence."""

import base64
import io
import json
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from PIL import Image

from src.core.config import settings
from src.core.exceptions import NotFoundError, ValidationError
from src.core.logging import get_logger
from src.core.persistence.enums import ProviderCapability, ProviderType
from src.core.persistence.models.provider import Provider
from src.image_gen.schemas import (
    GeneratedImageItem,
    ImageGenRequest,
    ImageGenResponse,
    ImageHistoryResponse,
    ImageModelsResponse,
    ImageProvidersResponse,
    ImageProviderSummary,
    Img2ImgRequest,
)
from src.provider.image.adapters import get_image_adapter, supports_image_generation
from src.provider.image.adapters.base import ImageGenAdapter, RawImageResult

logger = get_logger(__name__)

_IMAGE_ID_RE = re.compile(r"^[a-f0-9]{16,32}$")
_FORMAT_MAP: dict[str, tuple[str, str]] = {
    "PNG": (".png", "image/png"),
    "JPEG": (".jpg", "image/jpeg"),
    "WEBP": (".webp", "image/webp"),
    "GIF": (".gif", "image/gif"),
    "AVIF": (".avif", "image/avif"),
}
_EXT_TO_MIME = dict(_FORMAT_MAP.values())


class ImageProviderReader(Protocol):
    """Structural read port over the unified providers table (avoids cross-slice repo import)."""

    def find_by_id(self, entity_id: str) -> Provider | None: ...

    def find_all(self) -> list[Provider]: ...


def _configured_default_model(provider_type: ProviderType) -> str | None:
    if provider_type == ProviderType.GOOGLE:
        return settings.image_gen.google_default_model or None
    if provider_type == ProviderType.OPENAI:
        return settings.image_gen.openai_default_model or None
    if provider_type == ProviderType.ARLIAI:
        return settings.image_gen.arliai_default_model or None
    return None


def _generated_dir() -> Path:
    directory = Path(settings.storage_path).resolve() / "generated_images"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _inspect_image(data: bytes) -> tuple[str, str, int | None, int | None]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "PNG").upper()
            ext, mime = _FORMAT_MAP.get(fmt, (".png", "image/png"))
            return ext, mime, img.width, img.height
    except Exception:
        return ".png", "image/png", None, None


def _validate_image_id(image_id: str) -> str:
    if not _IMAGE_ID_RE.fullmatch(image_id):
        raise NotFoundError("Generated image", image_id)
    return image_id


class ImageGenService:
    """Service layer resolving image-capable providers from the unified providers table."""

    def __init__(
        self,
        provider_reader: ImageProviderReader,
        *,
        adapter_factory: Callable[[Provider], ImageGenAdapter] = get_image_adapter,
    ) -> None:
        self.provider_reader = provider_reader
        self.adapter_factory = adapter_factory

    def _image_providers(self) -> list[Provider]:
        return [
            p for p in self.provider_reader.find_all() if p.has_capability(ProviderCapability.IMAGE)
        ]

    def _resolve_adapter(self, provider_id: str | None) -> ImageGenAdapter:
        if not settings.image_gen.enabled:
            raise ValidationError("Image generation is disabled (IMAGE_GEN__ENABLED=false).")

        if provider_id is not None:
            provider = self.provider_reader.find_by_id(provider_id)
            if provider is None:
                raise NotFoundError("Provider", provider_id)
            if not provider.has_capability(ProviderCapability.IMAGE):
                raise ValidationError(
                    f"Provider '{provider.name}' does not support image generation."
                )
            if not provider.enabled:
                raise ValidationError(f"Provider '{provider.name}' is disabled.")
        else:
            candidates = [
                p
                for p in self._image_providers()
                if p.enabled and supports_image_generation(p.provider_type)
            ]
            if not candidates:
                raise ValidationError(
                    "No enabled image-capable provider is configured. "
                    "Enable a provider with image capability (e.g. Arli AI)."
                )
            provider = next(
                (p for p in candidates if p.has_api_key_for(ProviderCapability.IMAGE)),
                candidates[0],
            )

        adapter = self.adapter_factory(provider)
        if not adapter.is_configured():
            env_var = adapter.env_var_name or "API key"
            raise ValidationError(
                f"Provider '{provider.name}' requires the {env_var} environment variable "
                "for image generation."
            )
        return adapter

    def _resolve_model(self, adapter: ImageGenAdapter, requested: str | None) -> str:
        model = (requested or "").strip() or (adapter.default_model or "").strip()
        if not model:
            raise ValidationError(
                f"No model specified and no default image model configured for "
                f"provider '{adapter.provider_name}'."
            )
        return model

    def list_providers(self) -> ImageProvidersResponse:
        """List all providers advertising the ``image`` capability."""
        items = [
            ImageProviderSummary(
                id=p.id,
                name=p.name,
                provider_type=p.provider_type.value,
                base_url=p.get_base_url_for(ProviderCapability.IMAGE),
                env_var_name=p.get_env_var_name_for(ProviderCapability.IMAGE),
                api_key_configured=p.has_api_key_for(ProviderCapability.IMAGE),
                enabled=p.enabled,
                supported=supports_image_generation(p.provider_type),
                default_model=_configured_default_model(p.provider_type),
            )
            for p in self._image_providers()
        ]
        return ImageProvidersResponse(enabled=settings.image_gen.enabled, items=items)

    def list_models(self, provider_id: str | None = None) -> ImageModelsResponse:
        """List callable generation models from the chosen (or default) image provider."""
        adapter = self._resolve_adapter(provider_id)
        return ImageModelsResponse(
            provider_id=adapter.provider_id,
            provider=adapter.provider_name,
            configured=True,
            default_model=adapter.default_model,
            models=adapter.list_models(),
        )

    def _finalize(
        self,
        adapter: ImageGenAdapter,
        req: ImageGenRequest,
        model: str,
        result: RawImageResult,
    ) -> ImageGenResponse:
        created_at = datetime.now(UTC).isoformat()
        items: list[GeneratedImageItem] = []
        storage_dir = _generated_dir() if req.save else None

        for idx, raw_bytes in enumerate(result.images):
            ext, mime, width, height = _inspect_image(raw_bytes)
            seed = result.seeds[idx] if idx < len(result.seeds) else None
            image_id: str | None = None
            url: str | None = None

            if storage_dir is not None:
                image_id = uuid.uuid4().hex
                img_path = storage_dir / f"{image_id}{ext}"
                meta_path = storage_dir / f"{image_id}.json"
                img_path.write_bytes(raw_bytes)
                stored_item = GeneratedImageItem(
                    id=image_id,
                    url=f"/api/image-gen/images/{image_id}",
                    content_type=mime,
                    width=width,
                    height=height,
                    seed=seed,
                    provider_id=adapter.provider_id,
                    provider=adapter.provider_name,
                    model=model,
                    prompt=req.prompt,
                    negative_prompt=req.negative_prompt,
                    created_at=created_at,
                )
                meta_path.write_text(
                    json.dumps(
                        {
                            "ext": ext,
                            **stored_item.model_dump(exclude={"data_base64"}),
                        }
                    )
                )
                url = stored_item.url

            inline_b64 = (
                base64.b64encode(raw_bytes).decode("ascii")
                if (not req.save or req.include_base64)
                else None
            )
            items.append(
                GeneratedImageItem(
                    id=image_id,
                    url=url,
                    content_type=mime,
                    width=width,
                    height=height,
                    seed=seed,
                    provider_id=adapter.provider_id,
                    provider=adapter.provider_name,
                    model=model,
                    prompt=req.prompt,
                    negative_prompt=req.negative_prompt,
                    created_at=created_at,
                    data_base64=inline_b64,
                )
            )

        return ImageGenResponse(
            provider_id=adapter.provider_id,
            provider=adapter.provider_name,
            model=model,
            images=items,
            info=result.info,
        )

    def txt2img(self, req: ImageGenRequest) -> ImageGenResponse:
        """Generate image(s) from a text prompt."""
        adapter = self._resolve_adapter(req.provider_id)
        model = self._resolve_model(adapter, req.model)
        result = adapter.txt2img(req.model_copy(update={"model": model}))
        return self._finalize(adapter, req, model, result)

    def img2img(self, req: Img2ImgRequest) -> ImageGenResponse:
        """Generate image(s) from an initial image and prompt."""
        adapter = self._resolve_adapter(req.provider_id)
        model = self._resolve_model(adapter, req.model)
        result = adapter.img2img(req.model_copy(update={"model": model}))
        return self._finalize(adapter, req, model, result)

    def list_history(self, limit: int = 50) -> ImageHistoryResponse:
        """Return saved generated images sorted newest-first."""
        storage_dir = _generated_dir()
        items: list[GeneratedImageItem] = []
        for meta_path in storage_dir.glob("*.json"):
            if not _IMAGE_ID_RE.fullmatch(meta_path.stem):
                continue
            try:
                raw = json.loads(meta_path.read_text())
                if not isinstance(raw, dict):
                    continue
                items.append(GeneratedImageItem.model_validate(raw))
            except OSError, ValueError:
                logger.debug("image_gen_sidecar_skipped", path=str(meta_path), exc_info=True)
        items.sort(key=lambda item: item.created_at, reverse=True)
        return ImageHistoryResponse(items=items[:limit])

    def get_image_file(self, image_id: str) -> tuple[Path, str]:
        """Locate the stored image file and MIME type for ``image_id``."""
        safe_id = _validate_image_id(image_id)
        storage_dir = _generated_dir()
        meta_path = storage_dir / f"{safe_id}.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text())
                ext = meta.get("ext")
                if isinstance(ext, str) and ext in _EXT_TO_MIME:
                    candidate = storage_dir / f"{safe_id}{ext}"
                    if candidate.is_file():
                        return candidate, _EXT_TO_MIME[ext]
            except OSError, ValueError:
                pass
        for ext, mime in _EXT_TO_MIME.items():
            candidate = storage_dir / f"{safe_id}{ext}"
            if candidate.is_file():
                return candidate, mime
        raise NotFoundError("Generated image", safe_id)

    def delete_image(self, image_id: str) -> None:
        """Delete a stored generated image and its metadata sidecar."""
        safe_id = _validate_image_id(image_id)
        storage_dir = _generated_dir()
        removed = False
        meta_path = storage_dir / f"{safe_id}.json"
        if meta_path.is_file():
            meta_path.unlink(missing_ok=True)
            removed = True
        for ext in _EXT_TO_MIME:
            candidate = storage_dir / f"{safe_id}{ext}"
            if candidate.is_file():
                candidate.unlink(missing_ok=True)
                removed = True
        if not removed:
            raise NotFoundError("Generated image", safe_id)
