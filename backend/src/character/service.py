"""Character business logic service"""

import json
from pathlib import Path
from typing import Any

from anyio import to_thread

from src.character.card_mapping import (
    _title_case_tag,
    build_character_from_card,
    character_to_card,
    map_card_gender,
    normalize_tags,
    parse_gender,
)
from src.character.card_parser import (
    ParsedCard,
    export_card_json,
    export_card_png,
    parse_card_json,
    parse_card_png,
)
from src.character.mare_bridge import (
    export_character_mare_avif,
    parse_aicc_bundle,
    parse_mare_avif,
)
from src.character.models import Character
from src.character.repository import CharacterRepository
from src.character.schemas import CharacterFormBase
from src.core.base_service import BaseCrudService
from src.core.config import settings
from src.core.exceptions import ValidationError
from src.core.logging import get_logger
from src.core.pagination import DEFAULT_PAGE_SIZE
from src.core.persistence import UnitOfWork
from src.core.utils.storage import (
    commit_avatar_change,
    delete_character_files,
    delete_entity_after_commit,
    save_character_avatar,
)
from src.core.utils.upload import UploadedFile
from src.lore.service import LoreService

logger = get_logger(__name__)

# Re-exported for unit tests importing private helpers from character.service.
_normalize_tags = normalize_tags
_build_character_from_card = build_character_from_card
_map_card_gender = map_card_gender
_ = _title_case_tag

_SCALAR_FIELDS = (
    "name",
    "description",
    "personality",
    "first_message",
    "scenario",
    "post_history_instructions",
    "custom_gender",
    "creator",
    "version",
    "system_prompt",
    "creator_notes",
    "species",
    "age",
)


class CharacterService(BaseCrudService[Character, CharacterRepository]):
    """Service for character-related business logic (inherits list_all/get_by_id)."""

    def __init__(
        self,
        character_repo: CharacterRepository,
        lore_service: LoreService,
        uow: UnitOfWork | None = None,
    ):
        super().__init__(character_repo, uow or UnitOfWork(character_repo.db), "Character")
        self.lore_service = lore_service

    def list_paginated(
        self, limit: int = DEFAULT_PAGE_SIZE, offset: int = 0, filters: dict[str, Any] | None = None
    ) -> tuple[list[Character], int]:
        """List characters with pagination and filtering"""
        return self.repo.find_paginated_ordered(limit, offset, filters)

    def _current_avatar_paths(self, character_id: str) -> tuple[str | None, ...]:
        row = self.repo.find_by_id(character_id)
        if row is None:
            return ()
        return (row.avatar, row.avatar_large, row.avatar_thumbnail)

    async def create(
        self, data: CharacterFormBase, avatar: UploadedFile | None = None
    ) -> Character:
        """Create a new character with optional versioned avatar upload."""
        if not data.name:
            raise ValidationError("Character name is required")

        character = Character(
            name=data.name,
            description=data.description,
            personality=data.personality,
            first_message=data.first_message,
            example_dialogues=self._parse_json_field(data.example_dialogues, "example_dialogues"),
            scenario=data.scenario,
            post_history_instructions=data.post_history_instructions,
            alternate_greetings=self._parse_json_field(
                data.alternate_greetings, "alternate_greetings"
            ),
            tags=normalize_tags(self._parse_json_field(data.tags, "tags")),
            gender=parse_gender(data.gender) if data.gender else None,
            custom_gender=data.custom_gender,
            creator=data.creator,
            version=data.version or 1,
            system_prompt=data.system_prompt,
            creator_notes=data.creator_notes,
            species=data.species,
            age=data.age,
        )
        created = self.repo.create(character)

        new_paths: tuple[str, str, str] | None = None
        if avatar:
            new_paths = await save_character_avatar(created.id, avatar)
            created.avatar, created.avatar_large, created.avatar_thumbnail = new_paths
            _ = self.repo.update(created)

        commit_avatar_change(
            self.uow,
            new_paths=new_paths,
            entity_label="character",
            entity_id=created.id,
        )
        return created

    async def update(
        self,
        character_id: str,
        data: CharacterFormBase,
        avatar: UploadedFile | None = None,
    ) -> Character:
        """Update character, replacing avatar atomically via versioned staging."""
        character = self.get_by_id(character_id)

        for field in _SCALAR_FIELDS:
            value = getattr(data, field)
            if value is not None:
                setattr(character, field, value)
        if data.gender is not None:
            character.gender = parse_gender(data.gender)
        if data.example_dialogues is not None:
            character.example_dialogues = self._parse_json_field(
                data.example_dialogues, "example_dialogues"
            )
        if data.alternate_greetings is not None:
            character.alternate_greetings = self._parse_json_field(
                data.alternate_greetings, "alternate_greetings"
            )
        if data.tags is not None:
            character.tags = normalize_tags(self._parse_json_field(data.tags, "tags"))

        old_paths = (character.avatar, character.avatar_large, character.avatar_thumbnail)
        new_paths: tuple[str, str, str] | None = None
        if avatar:
            new_paths = await save_character_avatar(character.id, avatar)
            character.avatar, character.avatar_large, character.avatar_thumbnail = new_paths

        updated = self.repo.update(character)
        commit_avatar_change(
            self.uow,
            new_paths=new_paths,
            old_paths=old_paths,
            entity_label="character",
            entity_id=character.id,
            current_paths_loader=lambda: self._current_avatar_paths(character.id),
        )
        return updated

    def delete(self, character_id: str) -> None:
        """Delete character in DB first; remove associated avatar files after commit."""
        character = self.get_by_id(character_id)
        delete_entity_after_commit(
            delete_row=lambda: self.repo.delete(character),
            uow=self.uow,
            cleanup=delete_character_files,
            entity_id=character_id,
        )

    async def _parse_uploaded_card(
        self, upload: UploadedFile
    ) -> tuple[ParsedCard, tuple[bytes, str] | None]:
        file_data = upload.data
        filename = upload.filename.lower()
        if filename.endswith(".png"):
            card = await to_thread.run_sync(parse_card_png, file_data)
            return card, (file_data, f"{card.name}.png")
        if filename.endswith(".json"):
            return parse_card_json(file_data.decode("utf-8")), None
        if filename.endswith(".avif"):
            card, avatar = await to_thread.run_sync(parse_mare_avif, file_data)
            avatar_tuple = (avatar, f"{card.name}.avif") if avatar else None
            return card, avatar_tuple
        if filename.endswith(".aicc"):
            card = await to_thread.run_sync(parse_aicc_bundle, file_data, upload.filename)
            return card, None
        raise ValidationError("Unsupported file format. Use .avif, .aicc, .png, or .json")

    async def import_card(self, upload: UploadedFile) -> Character:
        """Import a character from a MARE .avif, .aicc bundle, or TavernCard PNG/JSON."""
        try:
            card, avatar_payload = await self._parse_uploaded_card(upload)
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning("card_parse_failed", filename=upload.filename.lower(), error=str(e))
            raise ValidationError(
                "Failed to parse character card: unsupported or corrupt file."
            ) from e

        created = self.repo.create(build_character_from_card(card))
        self.lore_service.import_character_book(card.character_book, created.id, card.name)
        new_paths: tuple[str, str, str] | None = None
        if avatar_payload:
            new_paths = await save_character_avatar(
                created.id, UploadedFile(avatar_payload[0], avatar_payload[1])
            )
            created.avatar, created.avatar_large, created.avatar_thumbnail = new_paths
            _ = self.repo.update(created)

        commit_avatar_change(
            self.uow,
            new_paths=new_paths,
            entity_label="character",
            entity_id=created.id,
        )
        return created

    def export_as_json(self, character_id: str) -> str:
        """Export a character as TavernCard V2 JSON."""
        character = self.get_by_id(character_id)
        return export_card_json(self._character_to_card(character))

    def export_as_png(self, character_id: str) -> bytes:
        """Export a character as PNG with embedded V2 JSON in tEXt chunk."""
        character = self.get_by_id(character_id)
        card = self._character_to_card(character)

        avatar_data = None
        if character.avatar:
            avatar_path = Path(settings.storage_path) / character.avatar
            if avatar_path.exists():
                avatar_data = avatar_path.read_bytes()

        return export_card_png(card, avatar_data)

    def export_as_avif(self, character_id: str) -> bytes:
        """Export a character as a self-contained MARE 1.0 `.avif` container."""
        character = self.get_by_id(character_id)
        card = self._character_to_card(character)

        avatar_data = None
        if character.avatar:
            avatar_path = Path(settings.storage_path) / character.avatar
            if avatar_path.exists():
                avatar_data = avatar_path.read_bytes()

        return export_character_mare_avif(card, avatar_data)

    def _character_to_card(self, character: Character) -> ParsedCard:
        lorebooks = self.lore_service.list_for_character_with_entries(character.id)
        return character_to_card(character, lorebooks)

    def _parse_json_field(self, value: str | None, field_name: str):
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError as e:
            raise ValidationError(f"Invalid JSON format for {field_name}") from e
