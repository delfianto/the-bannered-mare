"""Character CRUD API endpoints"""

import json
import os
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse, Response

from src.character.dependencies import CharacterServiceDep
from src.character.schemas import (
    CharacterFilterParams,
    CharacterFormBase,
    CharacterResponse,
    MareBuildFormat,
    MareBuildRequest,
    MareInspectionResponse,
)
from src.core.config import settings
from src.core.exceptions import NotFoundError, ValidationError
from src.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from src.core.schemas import PaginatedResponse, page_response
from src.core.utils.upload import read_upload

router = APIRouter(prefix="/api/characters", tags=["characters"])


class CharacterFormPayload(CharacterFormBase):
    """Router-only transport: the service DTO plus the avatar upload. Kept here (not
    in schemas) so the FastAPI ``UploadFile`` type stays out of the service layer.
    An ``UploadFile`` field inside a ``Form()`` model is how FastAPI spreads the
    fields as individual multipart parts *and* accepts the file in one request.

    The route declares ``Form(media_type="multipart/form-data")`` explicitly: a
    ``Form()`` model defaults its OpenAPI request body to
    ``application/x-www-form-urlencoded``, which mislabels the contract for an
    endpoint that carries a binary avatar. The override only affects the generated
    schema (Starlette parses the real request by its Content-Type regardless)."""

    avatar: UploadFile | None = None


@router.get("", response_model=PaginatedResponse[CharacterResponse])
def list_characters(
    service: CharacterServiceDep,
    filter_params: CharacterFilterParams = Depends(),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="Items per page"),
):
    """List characters with pagination and filtering"""
    offset = (page - 1) * limit
    items, total = service.list_paginated(
        limit=limit, offset=offset, filters=filter_params.to_filter_dict()
    )

    return page_response(items, total, page, limit)


@router.post("", response_model=CharacterResponse, status_code=status.HTTP_201_CREATED)
async def create_character(
    service: CharacterServiceDep,
    data: Annotated[CharacterFormPayload, Form(media_type="multipart/form-data")],
):
    """Create a new character with optional avatar upload"""
    avatar_upload = await read_upload(data.avatar) if data.avatar else None
    form = CharacterFormBase(**data.model_dump(exclude={"avatar"}))
    return await service.create(form, avatar=avatar_upload)


@router.post("/import", response_model=CharacterResponse, status_code=status.HTTP_201_CREATED)
async def import_character(
    service: CharacterServiceDep,
    file: Annotated[
        UploadFile,
        File(description="MARE .avif, .aicc bundle, raw folder .zip, or TavernCard PNG/JSON file"),
    ],
    allow_errors: bool = Query(
        False, description="Allow compiling raw MARE folder archives with lint errors"
    ),
):
    """Import a character from MARE `.avif`, `.aicc`, raw folder `.zip`, or TavernCard PNG/JSON."""
    return await service.import_card(await read_upload(file), allow_errors=allow_errors)


@router.post(
    "/import-folder", response_model=CharacterResponse, status_code=status.HTTP_201_CREATED
)
async def import_character_folder(
    service: CharacterServiceDep,
    files: Annotated[list[UploadFile], File(description="Files from a raw MARE card folder")],
    allow_errors: bool = Query(
        False, description="Allow compiling raw MARE folders with lint errors"
    ),
):
    """Compile and import a raw MARE card folder uploaded as multiple files."""
    uploads = [await read_upload(f) for f in files]
    return await service.import_folder(uploads, allow_errors=allow_errors)


@router.post("/inspect", response_model=MareInspectionResponse)
async def inspect_character_card(
    service: CharacterServiceDep,
    file: Annotated[
        UploadFile,
        File(
            description="MARE .avif, YAML/JSON, raw folder .zip, .aicc bundle, or TavernCard PNG/JSON"
        ),
    ],
    public_key: Annotated[str | None, Form()] = None,
):
    """Deep read-only inspection of any supported card file without importing."""
    return await service.inspect_upload(await read_upload(file), public_key=public_key or None)


@router.post("/inspect-folder", response_model=MareInspectionResponse)
async def inspect_character_folder(
    service: CharacterServiceDep,
    files: Annotated[list[UploadFile], File(description="Files from a raw MARE card folder")],
    public_key: Annotated[str | None, Form()] = None,
):
    """Deep read-only inspection of an uploaded raw MARE folder without importing."""
    uploads = [await read_upload(f) for f in files]
    return await service.inspect_folder(uploads, public_key=public_key or None)


@router.post("/compile")
async def compile_character_archive(
    service: CharacterServiceDep,
    file: Annotated[UploadFile, File(description="ZIP archive containing a raw MARE card folder")],
    slim: Annotated[bool, Form()] = False,
    allow_errors: Annotated[bool, Form()] = False,
    signing_key: Annotated[str | None, Form()] = None,
):
    """Compile a raw MARE folder `.zip` into a self-contained `.avif` container."""
    compiled, filename = await service.compile_zip_upload(
        await read_upload(file),
        signing_key=signing_key or None,
        slim=slim,
        allow_errors=allow_errors,
    )
    return Response(
        content=compiled,
        media_type="image/avif",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/compile-folder")
async def compile_character_folder(
    service: CharacterServiceDep,
    files: Annotated[list[UploadFile], File(description="Files from a raw MARE card folder")],
    slim: Annotated[bool, Form()] = False,
    allow_errors: Annotated[bool, Form()] = False,
    signing_key: Annotated[str | None, Form()] = None,
):
    """Compile uploaded raw MARE folder files into a self-contained `.avif` container."""
    uploads = [await read_upload(f) for f in files]
    compiled, filename = await service.compile_folder_upload(
        uploads,
        signing_key=signing_key or None,
        slim=slim,
        allow_errors=allow_errors,
    )
    return Response(
        content=compiled,
        media_type="image/avif",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/mare/validate", response_model=MareInspectionResponse)
async def validate_mare_builder_draft(
    service: CharacterServiceDep,
    body: MareBuildRequest,
):
    """Validate and inspect a MARE 1.0 builder draft without saving it."""
    return await service.validate_draft(body.model_dump())


@router.post("/mare/build")
async def build_mare_card(
    service: CharacterServiceDep,
    payload: Annotated[str, Form(description="JSON-encoded MareBuildRequest payload")],
    output_format: Annotated[MareBuildFormat, Form()] = "avif",
    slim: Annotated[bool, Form()] = False,
    allow_errors: Annotated[bool, Form()] = False,
    signing_key: Annotated[str | None, Form()] = None,
    avatar: Annotated[UploadFile | None, File()] = None,
    images: Annotated[list[UploadFile] | None, File()] = None,
):
    """Build a MARE 1.0 `.avif`, raw folder `.zip`, `.mare.yaml`, or `.mare.json` artifact."""
    try:
        parsed = MareBuildRequest.model_validate(json.loads(payload))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid MARE builder payload: {exc}") from exc

    avatar_upload = await read_upload(avatar) if avatar else None
    extra_uploads = [await read_upload(img) for img in (images or [])]
    data, media_type, filename = await service.build_mare_artifact(
        parsed.model_dump(),
        output_format=output_format,
        avatar=avatar_upload,
        extra_images=extra_uploads,
        signing_key=signing_key or None,
        slim=slim,
        allow_errors=allow_errors,
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{character_id}", response_model=CharacterResponse)
def get_character(character_id: str, service: CharacterServiceDep):
    """Get character details by ID"""
    return service.get_by_id(character_id)


@router.get("/{character_id}/avatar")
def get_character_avatar(character_id: str, service: CharacterServiceDep):
    """Serve character avatar image"""
    character = service.get_by_id(character_id)

    if not character.avatar:
        raise NotFoundError(f"Character '{character.name}' has no avatar")

    avatar_full_path = os.path.join(settings.storage_path, character.avatar)
    if not os.path.exists(avatar_full_path):
        raise NotFoundError("Avatar file not found")

    return FileResponse(avatar_full_path)


@router.get("/{character_id}/avatar_large")
def get_character_avatar_large(character_id: str, service: CharacterServiceDep):
    """Serve the large (<=512px) full-portrait avatar"""
    character = service.get_by_id(character_id)

    if not character.avatar_large:
        raise NotFoundError(f"Character '{character.name}' has no large avatar")

    avatar_full_path = os.path.join(settings.storage_path, character.avatar_large)
    if not os.path.exists(avatar_full_path):
        raise NotFoundError("Large avatar file not found")

    return FileResponse(avatar_full_path)


@router.get("/{character_id}/avatar_thumbnail")
def get_character_avatar_thumbnail(character_id: str, service: CharacterServiceDep):
    """Serve character avatar thumbnail image"""
    character = service.get_by_id(character_id)

    if not character.avatar_thumbnail:
        raise NotFoundError(f"Character '{character.name}' has no avatar thumbnail")

    avatar_full_path = os.path.join(settings.storage_path, character.avatar_thumbnail)
    if not os.path.exists(avatar_full_path):
        raise NotFoundError("Avatar thumbnail file not found")

    return FileResponse(avatar_full_path)


@router.put("/{character_id}", response_model=CharacterResponse)
async def update_character(
    character_id: str,
    service: CharacterServiceDep,
    data: Annotated[CharacterFormPayload, Form(media_type="multipart/form-data")],
):
    """Update character"""
    avatar_upload = await read_upload(data.avatar) if data.avatar else None
    form = CharacterFormBase(**data.model_dump(exclude={"avatar"}))
    return await service.update(character_id, form, avatar=avatar_upload)


@router.get("/{character_id}/export/json")
def export_character_json(character_id: str, service: CharacterServiceDep):
    """Export character as TavernCard V2 JSON."""
    json_str = service.export_as_json(character_id)
    character = service.get_by_id(character_id)
    filename = f"{character.name}.json"
    return Response(
        content=json_str,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{character_id}/export/png")
def export_character_png(character_id: str, service: CharacterServiceDep):
    """Export character as PNG with embedded TavernCard V2 JSON."""
    png_bytes = service.export_as_png(character_id)
    character = service.get_by_id(character_id)
    filename = f"{character.name}.png"
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{character_id}/export/avif")
def export_character_avif(character_id: str, service: CharacterServiceDep):
    """Export character as a self-contained MARE 1.0 AVIF container."""
    avif_bytes = service.export_as_avif(character_id)
    character = service.get_by_id(character_id)
    filename = f"{character.name}.avif"
    return Response(
        content=avif_bytes,
        media_type="image/avif",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{character_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_character(character_id: str, service: CharacterServiceDep):
    """Delete character"""
    service.delete(character_id)
    return None
