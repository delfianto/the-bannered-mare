"""Image generation adapter protocol and raw result types."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from src.image_gen.schemas import ImageGenRequest, ImageModelInfo, Img2ImgRequest


@dataclass
class RawImageResult:
    """Raw decoded image bytes and metadata returned by an upstream backend."""

    images: list[bytes]
    info: dict[str, Any] | None = None
    seeds: list[int | None] = field(default_factory=list)


class ImageGenAdapter(Protocol):
    """Strategy interface for image generation backends."""

    provider_id: str
    provider_name: str
    env_var_name: str | None
    base_url: str

    @property
    def default_model(self) -> str | None:
        """Configured default model from settings, if any."""
        ...

    def is_configured(self) -> bool:
        """Return whether required credentials/settings are present."""
        ...

    def list_models(self) -> list[ImageModelInfo]:
        """Return callable image generation models."""
        ...

    def txt2img(self, req: ImageGenRequest) -> RawImageResult:
        """Generate image(s) from a text prompt."""
        ...

    def img2img(self, req: Img2ImgRequest) -> RawImageResult:
        """Generate image(s) from an initial image and text prompt."""
        ...
