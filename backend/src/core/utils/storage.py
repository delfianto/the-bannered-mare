"""File storage service for handling versioned character/persona avatars and assets."""

import io
import os
import shutil
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path

import aiofiles
from anyio import to_thread
from PIL import Image

from src.core.config import settings
from src.core.exceptions import ValidationError
from src.core.logging import get_logger
from src.core.persistence import UnitOfWork
from src.core.utils.upload import UploadedFile

logger = get_logger(__name__)

# Derived avatar tiers generated from every upload:
#   - large: bounded full portrait for the detail preview, home banner, grid.
#   - head:  square crop of the head, shown as a circle for chat / small avatars.
LARGE_SIZE = (512, 512)
HEAD_SIZE = (256, 256)

LARGE_FILENAME = "avatar_large.jpg"
HEAD_FILENAME = "avatar_thumbnail.jpg"
VERSIONS_DIRNAME = "versions"

MAX_AVATAR_SIZE = 20 * 1024 * 1024  # 20MB
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif"}
MAX_DIMENSIONS = (4096, 4096)


def validate_avatar(avatar: UploadedFile) -> None:
    """Validate an uploaded avatar (extension, size, integrity, dimensions)."""
    file_ext = os.path.splitext(avatar.filename)[1].lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file extension. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    if len(avatar.data) > MAX_AVATAR_SIZE:
        raise ValidationError(f"File too large. Max size: {MAX_AVATAR_SIZE // (1024 * 1024)}MB")

    try:
        img = Image.open(io.BytesIO(avatar.data))
        img.verify()

        img = Image.open(io.BytesIO(avatar.data))
        if img.width > MAX_DIMENSIONS[0] or img.height > MAX_DIMENSIONS[1]:
            raise ValidationError(
                f"Image dimensions too large. Max: {MAX_DIMENSIONS[0]}x{MAX_DIMENSIONS[1]}"
            )
    except ValidationError:
        raise
    except Exception as e:
        raise ValidationError(f"Invalid image file: {str(e)}") from e


def _crop_head_square(img: Image.Image) -> Image.Image:
    """Crop a square focused on the upper portion of a portrait."""
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = int((h - side) * 0.08) if h > side else 0
    return img.crop((left, top, left + side, top + side))


def _find_original(entity_dir: str) -> str | None:
    """Legacy fallback lookup for flat pre-versioned ``avatar_original.*`` files."""
    if not os.path.isdir(entity_dir):
        return None
    for name in sorted(os.listdir(entity_dir)):
        if name.startswith("avatar_original"):
            return os.path.join(entity_dir, name)
    return None


def _render_derivatives_from_original(
    original_full: str, out_dir: str, rel_prefix: str
) -> tuple[str, str]:
    """Render large + head-crop JPEGs from an explicit original path into ``out_dir``."""
    large_full = os.path.join(out_dir, LARGE_FILENAME)
    head_full = os.path.join(out_dir, HEAD_FILENAME)

    with Image.open(original_full) as src:
        rgb = src.convert("RGB") if src.mode != "RGB" else src

        large = rgb.copy()
        large.thumbnail(LARGE_SIZE)
        large.save(large_full, "JPEG", quality=88, optimize=True)

        head = _crop_head_square(rgb)
        if head.size != HEAD_SIZE:
            head = head.resize(HEAD_SIZE, Image.Resampling.LANCZOS)
        head.save(head_full, "JPEG", quality=85, optimize=True)

    return f"{rel_prefix}/{LARGE_FILENAME}", f"{rel_prefix}/{HEAD_FILENAME}"


def generate_avatar_derivatives(entity_type: str, entity_id: str) -> tuple[str, str]:
    """(Re)generate derived tiers from a legacy flat original, if present."""
    entity_dir = os.path.join(settings.storage_path, entity_type, entity_id)
    original_full = _find_original(entity_dir)
    if not original_full or not os.path.exists(original_full):
        return "", ""
    return _render_derivatives_from_original(
        original_full, entity_dir, f"{entity_type}/{entity_id}"
    )


async def _save_avatar(
    entity_type: str, entity_id: str, avatar: UploadedFile
) -> tuple[str, str, str]:
    """Stage an avatar under a unique versioned directory and render derivatives from it.

    Using a distinct directory per upload guarantees a failed commit never corrupts
    the previously saved avatar and concurrent replacements never collide or pick
    the wrong original across file extensions.
    """
    validate_avatar(avatar)

    version_id = uuid.uuid4().hex[:12]
    rel_prefix = f"{entity_type}/{entity_id}/{VERSIONS_DIRNAME}/{version_id}"
    version_dir = os.path.join(
        settings.storage_path, entity_type, entity_id, VERSIONS_DIRNAME, version_id
    )
    os.makedirs(version_dir, exist_ok=True)

    file_ext = os.path.splitext(avatar.filename)[1].lower() if avatar.filename else ".png"
    if file_ext not in ALLOWED_EXTENSIONS:
        file_ext = ".png"

    original_filename = f"avatar_original{file_ext}"
    original_full_path = os.path.join(version_dir, original_filename)

    async with aiofiles.open(original_full_path, "wb") as f:
        _ = await f.write(avatar.data)

    original_relative_path = f"{rel_prefix}/{original_filename}"

    try:
        large_relative_path, head_relative_path = await to_thread.run_sync(
            _render_derivatives_from_original,
            original_full_path,
            version_dir,
            rel_prefix,
        )
    except Exception:
        logger.warning(
            "avatar_derivative_failed",
            entity_type=entity_type,
            entity_id=entity_id,
            version_id=version_id,
            exc_info=True,
        )
        large_relative_path, head_relative_path = "", ""

    return original_relative_path, large_relative_path, head_relative_path


async def save_character_avatar(character_id: str, avatar: UploadedFile) -> tuple[str, str, str]:
    """Stage a character avatar under a new versioned path and render its derivatives."""
    return await _save_avatar("characters", character_id, avatar)


async def save_persona_avatar(persona_id: str, avatar: UploadedFile) -> tuple[str, str, str]:
    """Stage a persona avatar under a new versioned path and render its derivatives."""
    return await _save_avatar("personas", persona_id, avatar)


def _safe_storage_path(rel_path: str) -> Path | None:
    root = Path(settings.storage_path).resolve()
    target = (root / rel_path).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    if target == root:
        return None
    return target


def _unlink_avatar_file(rel_path: str | None, preserved: set[str]) -> Path | None:
    """Delete one unpreserved avatar file and return its parent directory for pruning."""
    if not rel_path or rel_path in preserved:
        return None
    full_path = _safe_storage_path(rel_path)
    if full_path is None:
        return None
    try:
        full_path.unlink(missing_ok=True)
    except OSError:
        logger.warning("avatar_file_cleanup_failed", path=rel_path, exc_info=True)
        return None
    return full_path.parent


def _prune_empty_version_dirs(candidate_dirs: set[Path]) -> None:
    """Prune now-empty version directories without touching non-empty parents."""
    for directory in candidate_dirs:
        if directory.name == VERSIONS_DIRNAME or directory.parent.name != VERSIONS_DIRNAME:
            continue
        try:
            if directory.exists() and not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            logger.debug("avatar_dir_prune_skipped", directory=str(directory), exc_info=True)


def cleanup_avatar_paths(
    paths: Iterable[str | None],
    *,
    preserve: Iterable[str | None] = (),
) -> None:
    """Remove obsolete avatar files safely (idempotent; skips any preserved paths)."""
    preserved = {p for p in preserve if p}
    candidate_dirs = {
        parent for rel_path in paths if (parent := _unlink_avatar_file(rel_path, preserved))
    }
    _prune_empty_version_dirs(candidate_dirs)


def commit_avatar_change(
    uow: UnitOfWork,
    *,
    new_paths: tuple[str, str, str] | None,
    old_paths: tuple[str | None, ...] = (),
    entity_label: str = "entity",
    entity_id: str = "",
    current_paths_loader: Callable[[], Iterable[str | None]] | None = None,
) -> None:
    """Commit DB changes, cleaning up staged files on failure or obsolete files on success."""
    try:
        uow.commit()
    except Exception:
        if new_paths is not None:
            try:
                cleanup_avatar_paths(new_paths)
            except Exception:
                logger.warning(
                    "avatar_cleanup_after_failed_commit_failed",
                    entity_label=entity_label,
                    entity_id=entity_id,
                    exc_info=True,
                )
        raise

    if new_paths is not None and old_paths:
        preserve: set[str | None] = set(new_paths)
        if current_paths_loader is not None:
            try:
                preserve.update(current_paths_loader())
            except Exception:
                # If we can't verify the live row's paths, skip deleting old files rather
                # than risking deletion of an active avatar from a concurrent replacement.
                logger.warning(
                    "avatar_preserve_check_failed",
                    entity_label=entity_label,
                    entity_id=entity_id,
                    exc_info=True,
                )
                return
        cleanup_avatar_paths(old_paths, preserve=preserve)


def _delete_entity_files(entity_type: str, entity_id: str) -> None:
    """Idempotently remove all stored files for an entity (best-effort after commit)."""
    entity_dir = os.path.join(settings.storage_path, entity_type, entity_id)
    if os.path.exists(entity_dir):
        shutil.rmtree(entity_dir, ignore_errors=True)


def delete_character_files(character_id: str) -> None:
    """Delete all files associated with a character."""
    _delete_entity_files("characters", character_id)


def delete_persona_files(persona_id: str) -> None:
    """Delete all files associated with a persona."""
    _delete_entity_files("personas", persona_id)


def delete_entity_after_commit(
    *,
    delete_row: Callable[[], None],
    uow: UnitOfWork,
    cleanup: Callable[[str], None],
    entity_id: str,
) -> None:
    """Delete the DB row and commit first; remove files only after commit succeeds."""
    delete_row()
    uow.commit()
    try:
        cleanup(entity_id)
    except Exception:
        logger.warning("avatar_delete_after_commit_failed", entity_id=entity_id, exc_info=True)


def ensure_storage_directories() -> None:
    """Ensure all required storage directories exist on application startup."""
    directories = [
        os.path.join(settings.storage_path, "characters"),
        os.path.join(settings.storage_path, "personas"),
        os.path.join(settings.storage_path, "generated_images"),
        os.path.join(settings.storage_path, "temp"),
    ]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
