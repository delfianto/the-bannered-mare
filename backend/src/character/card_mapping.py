"""Pure Character <-> TavernCard mapping and tag/gender normalization helpers.

Extracted from ``CharacterService`` to keep the service focused on persistence
orchestration and lower per-function complexity.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from src.character.card_parser import ParsedCard, split_example_dialogues
from src.character.models import Character
from src.core.exceptions import ValidationError
from src.core.persistence.enums import Gender

_TAG_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_KNOWN_TAG_ACRONYMS = {"OC", "NSFW", "SFW", "POV"}
_MAX_ACRONYM_LEN = 5


def _title_case_word(word: str) -> str:
    upper = word.upper()
    if upper in _KNOWN_TAG_ACRONYMS:
        return upper
    if 2 <= len(word) <= _MAX_ACRONYM_LEN and word.isupper():
        return word
    return word[:1].upper() + word[1:].lower()


def _title_case_tag(tag: str) -> str:
    return _TAG_WORD_RE.sub(lambda m: _title_case_word(m.group()), tag)


def normalize_tags(tags: list[str] | None) -> list[str] | None:
    """Title-case every tag while preserving domain acronyms."""
    return [_title_case_tag(t) for t in tags] if tags else tags


def parse_gender(value: str) -> Gender:
    """Parse a gender string to the enum, or raise ValidationError."""
    try:
        return Gender(value.lower())
    except ValueError:
        raise ValidationError(
            f"Invalid gender value. Must be one of: {', '.join(g.value for g in Gender)}"
        ) from None


def map_card_gender(
    gender: str | None, custom_gender: str | None
) -> tuple[Gender | None, str | None]:
    """Resolve card gender strings to ``(Gender, custom_gender)`` without failing."""
    if gender:
        try:
            parsed = parse_gender(gender.strip())
        except ValidationError:
            parsed = Gender.OTHERS
        if parsed is not Gender.OTHERS:
            return parsed, None
        return Gender.OTHERS, gender
    if custom_gender:
        return Gender.OTHERS, custom_gender
    return None, None


def build_character_from_card(card: ParsedCard) -> Character:
    """Construct an unsaved Character ORM instance from a parsed card."""
    example_list = split_example_dialogues(card.example_dialogues) or None
    gender_enum, custom_gender = map_card_gender(card.gender, card.custom_gender)

    return Character(
        name=card.name,
        description=card.description or None,
        personality=card.personality or None,
        first_message=card.first_message or None,
        example_dialogues=example_list,
        scenario=card.scenario or None,
        system_prompt=card.system_prompt or None,
        post_history_instructions=card.post_history_instructions or None,
        creator_notes=card.creator_notes or None,
        creator=card.creator or None,
        character_version=card.character_version or None,
        alternate_greetings=card.alternate_greetings or None,
        tags=normalize_tags(card.tags) or None,
        species=card.species or None,
        age=card.age or None,
        gender=gender_enum,
        custom_gender=custom_gender,
        version=2,
    )


def _export_lore_entry(entry: Any) -> dict[str, Any]:
    return {
        "keys": entry.keys,
        "content": entry.content,
        "constant": entry.constant,
        "enabled": entry.enabled,
        "name": entry.name,
        "secondary_keys": entry.secondary_keys,
        "case_sensitive": entry.case_sensitive,
        "use_regex": entry.use_regex,
        "match_whole_words": entry.match_whole_words,
        "position": entry.position.value,
        "depth": entry.depth,
        "role": entry.role.value,
        "priority": entry.priority,
        "ignore_budget": entry.ignore_budget,
        "order": entry.order,
    }


def _export_character_book(lorebooks: Sequence[Any]) -> dict[str, Any]:
    if not lorebooks:
        return {}
    lorebook = lorebooks[0]
    return {
        "name": lorebook.name,
        "description": lorebook.description or "",
        "entries": [_export_lore_entry(entry) for entry in lorebook.entries],
    }


def character_to_card(character: Character, lorebooks: Sequence[Any]) -> ParsedCard:
    """Map a Character ORM instance and its lorebooks to a ParsedCard for export."""
    example_str = (
        "\n".join(f"<START>\n{block}" for block in character.example_dialogues)
        if character.example_dialogues
        else ""
    )
    return ParsedCard(
        name=character.name,
        description=character.description or "",
        personality=character.personality or "",
        first_message=character.first_message or "",
        example_dialogues=example_str,
        scenario=character.scenario or "",
        system_prompt=character.system_prompt or "",
        post_history_instructions=character.post_history_instructions or "",
        creator_notes=character.creator_notes or "",
        creator=character.creator or "",
        character_version=character.character_version or "",
        alternate_greetings=character.alternate_greetings or [],
        tags=character.tags or [],
        character_book=_export_character_book(lorebooks),
        species=character.species or "",
        gender=character.gender.value if character.gender else "",
        custom_gender=character.custom_gender or "",
        age=character.age or "",
    )
