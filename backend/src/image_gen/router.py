"""API routes for image generation."""

from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import FileResponse

from src.image_gen.dependencies import ImageGenServiceDep
from src.image_gen.schemas import (
    ImageGenRequest,
    ImageGenResponse,
    ImageHistoryResponse,
    ImageModelsResponse,
    ImageProvidersResponse,
    Img2ImgRequest,
)

router = APIRouter(prefix="/api/image-gen", tags=["image-gen"])


@router.get("/providers", response_model=ImageProvidersResponse)
def list_image_providers(service: ImageGenServiceDep) -> ImageProvidersResponse:
    """List providers exposing the image generation capability."""
    return service.list_providers()


@router.get("/models", response_model=ImageModelsResponse)
def list_models(
    service: ImageGenServiceDep,
    provider_id: Annotated[
        str | None,
        Query(description="Image-capable provider ID; defaults to the first ready provider"),
    ] = None,
) -> ImageModelsResponse:
    """List callable image generation models from the selected provider."""
    return service.list_models(provider_id=provider_id)


@router.post("/txt2img", response_model=ImageGenResponse, status_code=status.HTTP_201_CREATED)
def generate_txt2img(
    payload: ImageGenRequest,
    service: ImageGenServiceDep,
) -> ImageGenResponse:
    """Generate image(s) from a text prompt."""
    return service.txt2img(payload)


@router.post("/img2img", response_model=ImageGenResponse, status_code=status.HTTP_201_CREATED)
def generate_img2img(
    payload: Img2ImgRequest,
    service: ImageGenServiceDep,
) -> ImageGenResponse:
    """Generate image(s) from an initial image and text prompt."""
    return service.img2img(payload)


@router.get("/history", response_model=ImageHistoryResponse)
def list_history(
    service: ImageGenServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ImageHistoryResponse:
    """List saved generated images newest-first."""
    return service.list_history(limit=limit)


@router.get("/images/{image_id}")
def get_image(
    image_id: str,
    service: ImageGenServiceDep,
) -> FileResponse:
    """Serve a saved generated image."""
    path, media_type = service.get_image_file(image_id)
    return FileResponse(path, media_type=media_type)


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(
    image_id: str,
    service: ImageGenServiceDep,
) -> None:
    """Delete a saved generated image and its metadata sidecar."""
    service.delete_image(image_id)
