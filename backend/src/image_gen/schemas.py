"""Pydantic schemas for image generation endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class ImageModelDefaults(BaseModel):
    """Per-model recommended generation defaults reported by the backend."""

    sampler_name: str | None = None
    steps: int | None = None
    cfg_scale: float | None = None
    width: int | None = None
    height: int | None = None
    batch_size: int | None = None


class ImageModelInfo(BaseModel):
    """Metadata for a callable image generation model."""

    id: str
    name: str
    model_type: str | None = None
    engine: str | None = None
    max_steps: int | None = None
    max_batch_size: int | None = None
    max_cfg_scale: float | None = None
    size_multiple: int | None = None
    supports_img2img: bool = True
    supports_inpaint: bool = False
    recommended_prompt: str = ""
    recommended_negative_prompt: str = ""
    defaults: ImageModelDefaults = Field(default_factory=ImageModelDefaults)


class ImageProviderSummary(BaseModel):
    """A provider connection that exposes image generation."""

    id: str
    name: str
    provider_type: str
    base_url: str
    env_var_name: str | None = None
    api_key_configured: bool
    enabled: bool
    supported: bool = Field(
        description="Whether the backend ships an image generation adapter for this provider_type"
    )
    default_model: str | None = Field(
        default=None,
        description="Default model configured in settings (IMAGE_GEN__*_DEFAULT_MODEL)",
    )


class ImageProvidersResponse(BaseModel):
    """Image-capable providers registered in the unified providers table."""

    enabled: bool
    items: list[ImageProviderSummary]


class ImageModelsResponse(BaseModel):
    """Available generation models from the selected image provider."""

    provider_id: str
    provider: str
    configured: bool
    default_model: str | None = None
    models: list[ImageModelInfo]


class ImageGenRequest(BaseModel):
    """Shared request fields for text-to-image generation."""

    provider_id: str | None = Field(
        default=None,
        description="Image-capable provider ID; defaults to the first ready provider",
    )
    model: str | None = Field(
        default=None,
        min_length=1,
        description="Image model ID; defaults to the provider's configured *_default_model",
    )
    prompt: str = Field(..., min_length=1, description="Positive generation prompt")
    negative_prompt: str | None = Field(default=None, description="Negative prompt (SD.Next/Arli)")
    width: int = Field(default=1024, ge=64, le=2048)
    height: int = Field(default=1024, ge=64, le=2048)
    aspect_ratio: str | None = Field(
        default=None,
        description="Aspect ratio override for Gemini (e.g. 1:1, 3:4, 16:9)",
    )
    image_size: str | None = Field(
        default=None,
        description="Resolution tier for Gemini (e.g. 1K, 2K, 4K, 8K)",
    )
    quality: str | None = Field(
        default=None,
        description="Quality tier for OpenAI (low, medium, high, xhigh, max, auto)",
    )
    background: str | None = Field(
        default=None,
        description="Background mode for OpenAI (auto, opaque, transparent)",
    )
    output_format: str | None = Field(
        default=None,
        description="Output format for OpenAI (png, jpeg, webp, gif)",
    )
    moderation: str | None = Field(
        default=None,
        description="Moderation level for OpenAI (auto, low)",
    )
    steps: int | None = Field(default=None, ge=1, le=200)
    cfg_scale: float | None = Field(default=None, ge=0.0, le=30.0)
    sampler_name: str | None = Field(default=None)
    seed: int | None = Field(default=None, description="Negative or null chooses a random seed")
    batch_size: int = Field(default=1, ge=1, le=4)
    clip_skip: int | None = Field(default=None, ge=1, le=12)
    save: bool = Field(
        default=True,
        description="Persist generated images under STORAGE_PATH/generated_images",
    )
    include_base64: bool = Field(
        default=False,
        description="Include raw base64 bytes even when saved to disk",
    )


class Img2ImgRequest(ImageGenRequest):
    """Request fields for image-to-image generation."""

    init_image_base64: str = Field(
        ..., min_length=1, description="Base64 image (data URI prefix accepted)"
    )
    denoising_strength: float = Field(default=0.7, ge=0.0, le=1.0)
    mask_base64: str | None = Field(default=None, description="Optional inpainting mask (base64)")


class GeneratedImageItem(BaseModel):
    """Metadata (and optional inline bytes) for a single generated image."""

    id: str | None = None
    url: str | None = None
    content_type: str
    width: int | None = None
    height: int | None = None
    seed: int | None = None
    provider_id: str | None = None
    provider: str | None = None
    model: str
    prompt: str
    negative_prompt: str | None = None
    created_at: str
    data_base64: str | None = None


class ImageGenResponse(BaseModel):
    """Response from txt2img or img2img generation."""

    provider_id: str
    provider: str
    model: str
    images: list[GeneratedImageItem]
    info: dict[str, Any] | None = None


class ImageHistoryResponse(BaseModel):
    """Saved generated images ordered newest-first."""

    items: list[GeneratedImageItem]
