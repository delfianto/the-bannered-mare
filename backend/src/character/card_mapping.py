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


def _or_none(value: str | None) -> str | None:
    return value or None


def _or_none_list(value: list[str] | None) -> list[str] | None:
    return value or None


def build_character_from_card(card: ParsedCard) -> Character:
    """Construct an unsaved Character ORM instance from a parsed card."""
    example_list = split_example_dialogues(card.example_dialogues) or None
    gender_enum, custom_gender = map_card_gender(card.gender, card.custom_gender)

    return Character(
        name=card.name,
        description=_or_none(card.description),
        personality=_or_none(card.personality),
        first_message=_or_none(card.first_message),
        example_dialogues=example_list,
        scenario=_or_none(card.scenario),
        system_prompt=_or_none(card.system_prompt),
        post_history_instructions=_or_none(card.post_history_instructions),
        creator_notes=_or_none(card.creator_notes),
        creator=_or_none(card.creator),
        character_version=_or_none(card.character_version),
        alternate_greetings=_or_none_list(card.alternate_greetings),
        tags=_or_none_list(normalize_tags(card.tags)),
        species=_or_none(card.species),
        age=_or_none(card.age),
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


def _or_empty(value: str | None) -> str:
    return value or ""


def _or_empty_list(value: list[str] | None) -> list[str]:
    return value or []


def _format_example_dialogues(examples: list[str] | None) -> str:
    if not examples:
        return ""
    return "\n".join(f"<START>\n{block}" for block in examples)


def character_to_card(character: Character, lorebooks: Sequence[Any]) -> ParsedCard:
    """Map a Character ORM instance and its lorebooks to a ParsedCard for export."""
    return ParsedCard(
        name=character.name,
        description=_or_empty(character.description),
        personality=_or_empty(character.personality),
        first_message=_or_empty(character.first_message),
        example_dialogues=_format_example_dialogues(character.example_dialogues),
        scenario=_or_empty(character.scenario),
        system_prompt=_or_empty(character.system_prompt),
        post_history_instructions=_or_empty(character.post_history_instructions),
        creator_notes=_or_empty(character.creator_notes),
        creator=_or_empty(character.creator),
        character_version=_or_empty(character.character_version),
        alternate_greetings=_or_empty_list(character.alternate_greetings),
        tags=_or_empty_list(character.tags),
        character_book=_export_character_book(lorebooks),
        species=_or_empty(character.species),
        gender=character.gender.value if character.gender else "",
        custom_gender=_or_empty(character.custom_gender),
        age=_or_empty(character.age),
    )
