"""Image generation adapter registry keyed by ProviderType."""

from collections.abc import Callable

from src.core.exceptions import ValidationError
from src.core.persistence.enums import ProviderType
from src.core.persistence.models.provider import Provider
from src.provider.image.adapters.arliai import ArliAIImageAdapter
from src.provider.image.adapters.base import ImageGenAdapter, RawImageResult
from src.provider.image.adapters.gemini import GeminiImageAdapter
from src.provider.image.adapters.openai import OpenAIImageAdapter

_REGISTRY: dict[ProviderType, Callable[[Provider], ImageGenAdapter]] = {
    ProviderType.ARLIAI: ArliAIImageAdapter,
    ProviderType.GOOGLE: GeminiImageAdapter,
    ProviderType.OPENAI: OpenAIImageAdapter,
}


def supports_image_generation(provider_type: ProviderType) -> bool:
    """Return whether an image generation adapter exists for ``provider_type``."""
    return provider_type in _REGISTRY


def get_image_adapter(provider: Provider) -> ImageGenAdapter:
    """Instantiate the image generation adapter for a ``Provider`` row."""
    cls = _REGISTRY.get(provider.provider_type)
    if cls is None:
        raise ValidationError(
            f"Provider '{provider.name}' ({provider.provider_type.value}) does not have "
            "an image generation adapter yet."
        )
    return cls(provider)


__all__ = [
    "ImageGenAdapter",
    "RawImageResult",
    "get_image_adapter",
    "supports_image_generation",
]
