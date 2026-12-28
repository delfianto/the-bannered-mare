"""Persona business logic service"""

from typing import Any

from src.core.base_service import BaseCrudService, apply_update, set_as_default
from src.core.pagination import DEFAULT_PAGE_SIZE
from src.core.persistence import UnitOfWork, gen_id
from src.core.utils.storage import (
    commit_avatar_change,
    delete_entity_after_commit,
    delete_persona_files,
    save_persona_avatar,
)
from src.core.utils.upload import UploadedFile
from src.persona.models import Persona
from src.persona.repository import PersonaRepository

_EDITABLE = {"name", "description", "is_default"}


class PersonaService(BaseCrudService[Persona, PersonaRepository]):
    """Service for persona-related business logic (inherits list_all/get_by_id)."""

    def __init__(self, persona_repo: PersonaRepository, uow: UnitOfWork | None = None):
        super().__init__(persona_repo, uow or UnitOfWork(persona_repo.db), "Persona")

    def list_paginated(
        self, limit: int = DEFAULT_PAGE_SIZE, offset: int = 0, filters: dict[str, Any] | None = None
    ) -> tuple[list[Persona], int]:
        """List personas with pagination and filtering"""
        return self.repo.find_paginated_ordered(limit, offset, filters)

    def _current_avatar_paths(self, persona_id: str) -> tuple[str | None, ...]:
        row = self.repo.find_by_id(persona_id)
        if row is None:
            return ()
        return (row.avatar, row.avatar_large, row.avatar_thumbnail)

    async def create(
        self,
        name: str,
        description: str | None = None,
        is_default: bool = False,
        avatar: UploadedFile | None = None,
    ) -> Persona:
        """Create new persona with optional versioned avatar upload."""
        if is_default:
            self.repo.unset_all_defaults()

        persona = Persona(
            id=gen_id(),
            name=name,
            description=description,
            is_default=is_default,
        )
        created = self.repo.create(persona)

        new_paths: tuple[str, str, str] | None = None
        if avatar:
            new_paths = await save_persona_avatar(created.id, avatar)
            created.avatar, created.avatar_large, created.avatar_thumbnail = new_paths
            _ = self.repo.update(created)

        commit_avatar_change(
            self.uow,
            new_paths=new_paths,
            entity_label="persona",
            entity_id=created.id,
        )
        return created

    async def update(
        self,
        persona_id: str,
        name: str | None = None,
        description: str | None = None,
        is_default: bool | None = None,
        avatar: UploadedFile | None = None,
    ) -> Persona:
        """Update persona (skip-on-None: only provided fields change)."""
        persona = self.get_by_id(persona_id)

        if is_default:
            self.repo.unset_all_defaults(exclude_id=persona_id)

        patch = {"name": name, "description": description, "is_default": is_default}
        apply_update(persona, {k: v for k, v in patch.items() if v is not None}, _EDITABLE)

        old_paths = (persona.avatar, persona.avatar_large, persona.avatar_thumbnail)
        new_paths: tuple[str, str, str] | None = None
        if avatar:
            new_paths = await save_persona_avatar(persona.id, avatar)
            persona.avatar, persona.avatar_large, persona.avatar_thumbnail = new_paths

        updated = self.repo.update(persona)
        commit_avatar_change(
            self.uow,
            new_paths=new_paths,
            old_paths=old_paths,
            entity_label="persona",
            entity_id=persona.id,
            current_paths_loader=lambda: self._current_avatar_paths(persona.id),
        )
        return updated

    def delete(self, persona_id: str) -> None:
        """Delete persona in DB first; remove associated avatar files after commit."""
        persona = self.get_by_id(persona_id)
        delete_entity_after_commit(
            delete_row=lambda: self.repo.delete(persona),
            uow=self.uow,
            cleanup=delete_persona_files,
            entity_id=persona_id,
        )

    def set_default(self, persona_id: str) -> Persona:
        """Set persona as default"""
        return set_as_default(self.repo, self.get_by_id(persona_id), self.uow)
