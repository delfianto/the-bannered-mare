"""Dependency injection providers for the image generation slice."""

from typing import Annotated

from fastapi import Depends

from src.core.persistence import DbSession
from src.image_gen.service import ImageGenService
from src.provider.repository import ProviderRepository


def get_image_gen_service(db: DbSession) -> ImageGenService:
    """Create an ``ImageGenService`` backed by the unified providers table."""
    return ImageGenService(ProviderRepository(db))


ImageGenServiceDep = Annotated[ImageGenService, Depends(get_image_gen_service)]
