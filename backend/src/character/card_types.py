"""Normalized data types shared across character card parsing and enrichment."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedCard:
    """Normalized character card data from any supported format."""

    name: str
    description: str = ""
    personality: str = ""
    first_message: str = ""
    example_dialogues: str = ""
    scenario: str = ""
    system_prompt: str = ""
    post_history_instructions: str = ""
    creator_notes: str = ""
    creator: str = ""
    character_version: str = ""
    alternate_greetings: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    extensions: dict[str, Any] = field(default_factory=dict)
    character_book: dict[str, Any] = field(default_factory=dict)
    species: str = ""
    gender: str = ""
    custom_gender: str = ""
    age: str = ""
    spec: str = "chara_card_v2"
    spec_version: str = "2.0"
