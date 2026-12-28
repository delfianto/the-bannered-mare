"""Tests for versioned avatar storage lifecycle and commit consistency (BE-06)."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from sqlalchemy.orm import Session
from src.character.models import Character
from src.character.repository import CharacterRepository
from src.character.schemas import CharacterFormBase
from src.character.service import CharacterService
from src.core.persistence import UnitOfWork
from src.core.utils.storage import (
    cleanup_avatar_paths,
    commit_avatar_change,
    delete_character_files,
    ensure_storage_directories,
    save_character_avatar,
)
from src.core.utils.upload import UploadedFile
from src.persona.models import Persona
from src.persona.repository import PersonaRepository
from src.persona.service import PersonaService


def _png_or_webp(color: tuple[int, int, int], fmt: str, filename: str) -> UploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=color).save(buf, format=fmt)
    return UploadedFile(buf.getvalue(), filename)


@pytest.fixture
def mock_settings(tmp_path: Path) -> Any:
    with patch("src.core.utils.storage.settings") as mock:
        mock.storage_path = str(tmp_path)
        yield mock


def test_ensure_storage_directories(mock_settings: Any) -> None:
    ensure_storage_directories()
    assert os.path.exists(os.path.join(mock_settings.storage_path, "characters"))
    assert os.path.exists(os.path.join(mock_settings.storage_path, "personas"))
    assert os.path.exists(os.path.join(mock_settings.storage_path, "temp"))


@pytest.mark.asyncio
async def test_save_character_avatar_uses_versioned_paths_and_exact_original(
    mock_settings: Any,
) -> None:
    red_png = _png_or_webp((255, 0, 0), "PNG", "red.png")
    blue_webp = _png_or_webp((0, 0, 255), "WEBP", "blue.webp")

    r_orig, r_large, r_thumb = await save_character_avatar("char123", red_png)
    b_orig, b_large, b_thumb = await save_character_avatar("char123", blue_webp)

    assert "/versions/" in r_orig and r_orig.endswith("/avatar_original.png")
    assert "/versions/" in b_orig and b_orig.endswith("/avatar_original.webp")
    assert os.path.dirname(r_orig) != os.path.dirname(b_orig)

    # Derivatives match their exact staged original even with multiple extensions present.
    root = Path(mock_settings.storage_path)
    with Image.open(root / r_large) as img:
        px = img.getpixel((10, 10))
        assert isinstance(px, tuple) and px[0] > 200 and px[2] < 50
    with Image.open(root / b_large) as img:
        px = img.getpixel((10, 10))
        assert isinstance(px, tuple) and px[2] > 200 and px[0] < 50
    assert (root / r_thumb).exists() and (root / b_thumb).exists()


def test_delete_character_files_is_idempotent(mock_settings: Any) -> None:
    char_dir = Path(mock_settings.storage_path) / "characters" / "char123"
    char_dir.mkdir(parents=True, exist_ok=True)
    delete_character_files("char123")
    assert not char_dir.exists()
    # Safe to retry after already removed.
    delete_character_files("char123")


def test_commit_avatar_change_preserves_currently_referenced_paths(mock_settings: Any) -> None:
    root = Path(mock_settings.storage_path)
    old_file = root / "characters" / "c1" / "versions" / "v1" / "avatar_original.png"
    new_file = root / "characters" / "c1" / "versions" / "v2" / "avatar_original.webp"
    old_file.parent.mkdir(parents=True, exist_ok=True)
    new_file.parent.mkdir(parents=True, exist_ok=True)
    old_file.write_bytes(b"old")
    new_file.write_bytes(b"new")

    old_rel = "characters/c1/versions/v1/avatar_original.png"
    new_rel = "characters/c1/versions/v2/avatar_original.webp"
    uow = MagicMock()

    # If the live DB row still references old_rel (concurrent replacement), do not delete it.
    commit_avatar_change(
        uow,
        new_paths=(new_rel, "", ""),
        old_paths=(old_rel,),
        current_paths_loader=lambda: (old_rel,),
    )
    assert old_file.exists()
    assert new_file.exists()

    # Once unreferenced, cleanup removes it and prunes the empty version dir.
    cleanup_avatar_paths((old_rel,), preserve=(new_rel,))
    assert not old_file.exists()
    assert not old_file.parent.exists()


@pytest.mark.asyncio
async def test_character_and_persona_commit_failures_and_replacements(
    db: Session, tmp_path: Path
) -> None:
    with patch("src.core.utils.storage.settings") as mock_cfg:
        mock_cfg.storage_path = str(tmp_path)

        # 1. Character create commit failure removes staged avatar.
        char_service = CharacterService(CharacterRepository(db), lore_service=MagicMock())
        with (
            patch.object(UnitOfWork, "commit", side_effect=RuntimeError("db fail")),
            pytest.raises(RuntimeError, match="db fail"),
        ):
            await char_service.create(
                CharacterFormBase(name="Temp"),
                avatar=_png_or_webp((255, 0, 0), "PNG", "a.png"),
            )
        assert list((tmp_path / "characters").rglob("avatar_*")) == []

        # 2. Create real character & persona with initial PNG avatars.
        char = await char_service.create(
            CharacterFormBase(name="Real"),
            avatar=_png_or_webp((255, 0, 0), "PNG", "initial.png"),
        )
        old_char_paths = (char.avatar, char.avatar_large, char.avatar_thumbnail)
        assert all(p and (tmp_path / p).exists() for p in old_char_paths)

        persona_service = PersonaService(PersonaRepository(db))
        persona = await persona_service.create(
            name="Hero", avatar=_png_or_webp((0, 255, 0), "PNG", "p_initial.png")
        )
        old_persona_paths = (persona.avatar, persona.avatar_large, persona.avatar_thumbnail)
        assert all(p and (tmp_path / p).exists() for p in old_persona_paths)

        # 3. Failed replacement preserves old avatar and removes staged WebP.
        with (
            patch.object(UnitOfWork, "commit", side_effect=RuntimeError("replace fail")),
            pytest.raises(RuntimeError, match="replace fail"),
        ):
            await char_service.update(
                char.id,
                CharacterFormBase(name="Real"),
                avatar=_png_or_webp((0, 0, 255), "WEBP", "bad.webp"),
            )
        assert all(p and (tmp_path / p).exists() for p in old_char_paths)
        assert list((tmp_path / "characters" / char.id).rglob("*.webp")) == []
        db.rollback()

        # 4. Successful replacement cleans up old PNG after commit and persists WebP.
        updated_char = await char_service.update(
            char.id,
            CharacterFormBase(name="Real"),
            avatar=_png_or_webp((0, 0, 255), "WEBP", "new.webp"),
        )
        assert updated_char.avatar and updated_char.avatar.endswith(".webp")
        assert (tmp_path / updated_char.avatar).exists()
        assert all(p and not (tmp_path / p).exists() for p in old_char_paths)

        # 5. Failed delete on BOTH persona and character preserves files on disk.
        with (
            patch.object(UnitOfWork, "commit", side_effect=RuntimeError("delete fail")),
            pytest.raises(RuntimeError, match="delete fail"),
        ):
            persona_service.delete(persona.id)
        assert all(p and (tmp_path / p).exists() for p in old_persona_paths)
        db.rollback()

        with (
            patch.object(UnitOfWork, "commit", side_effect=RuntimeError("delete fail")),
            pytest.raises(RuntimeError, match="delete fail"),
        ):
            char_service.delete(char.id)
        assert (tmp_path / updated_char.avatar).exists()
        db.rollback()

        # 6. Successful delete removes entity files after commit.
        persona_service.delete(persona.id)
        char_service.delete(char.id)
        assert not (tmp_path / "personas" / persona.id).exists()
        assert not (tmp_path / "characters" / char.id).exists()
        assert db.get(Persona, persona.id) is None
        assert db.get(Character, char.id) is None
