"""Pydantic schemas for Character API validation"""

from datetime import datetime
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.core.persistence.enums import Gender
from src.core.schemas import AvatarUrlMixin, BaseFilterParams

MareBuildFormat = Literal["avif", "zip", "yaml", "json"]


class CharacterBase(BaseModel):
    """Base character schema with common fields"""

    name: str = Field(..., min_length=1, max_length=100, description="Character name")
    description: str | None = Field(
        default=None, max_length=50000, description="Character description"
    )
    personality: str | None = Field(
        default=None, max_length=50000, description="Personality traits and behavior"
    )
    first_message: str | None = Field(
        default=None, max_length=50000, description="Initial greeting message"
    )
    example_dialogues: list[str] | None = Field(
        default=None, description="List of example dialogue strings"
    )
    scenario: str | None = Field(
        default=None, max_length=50000, description="Current scenario context"
    )
    post_history_instructions: str | None = Field(
        default=None, max_length=50000, description="Instructions after history"
    )
    alternate_greetings: list[str] | None = Field(
        default=None, description="Alternative first messages"
    )

    # Character Card Format fields
    tags: list[str] | None = Field(default=None, description="Tags for categorization")
    gender: Gender | None = Field(default=None, description="Character gender")
    custom_gender: str | None = Field(
        default=None, max_length=100, description="Custom gender value when gender is 'others'"
    )
    creator: str | None = Field(
        default=None, max_length=100, description="Character creator/author"
    )
    species: str | None = Field(default=None, max_length=100, description="Character species")
    age: str | None = Field(default=None, max_length=100, description="Character age")
    system_prompt: str | None = Field(
        default=None, max_length=50000, description="Per-character system prompt override"
    )
    creator_notes: str | None = Field(
        default=None, max_length=50000, description="Creator's notes (not sent to LLM)"
    )
    character_version: str | None = Field(
        default=None, max_length=100, description="Semantic version from card spec"
    )
    version: int = Field(default=1, description="Character card version")


class CharacterFilterParams(BaseFilterParams):
    """Query parameters for filtering characters"""

    name__ilike: str | None = Field(default=None, description="Search name")
    gender: Gender | None = Field(default=None, description="Filter by gender")
    tags__ilike: str | None = Field(default=None, description="Filter by tag content")
    created_at__ge: datetime | None = Field(default=None, description="Created after date")


class CharacterCreate(CharacterBase):
    """Schema for creating a new character"""

    pass


class CharacterUpdate(BaseModel):
    """Schema for updating a character"""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=50000)
    personality: str | None = Field(default=None, max_length=50000)
    first_message: str | None = Field(default=None, max_length=50000)
    example_dialogues: list[str] | None = None
    scenario: str | None = Field(default=None, max_length=50000)
    post_history_instructions: str | None = Field(default=None, max_length=50000)
    alternate_greetings: list[str] | None = None

    # Character Card Format fields
    tags: list[str] | None = None
    gender: Gender | None = None
    custom_gender: str | None = Field(default=None, max_length=100)
    creator: str | None = Field(default=None, max_length=100)
    species: str | None = Field(default=None, max_length=100)
    age: str | None = Field(default=None, max_length=100)
    system_prompt: str | None = Field(default=None, max_length=50000)
    creator_notes: str | None = Field(default=None, max_length=50000)
    character_version: str | None = Field(default=None, max_length=100)
    version: int | None = None


class CharacterFormBase(BaseModel):
    """Multipart create/update payload, declared once and consumed by both the
    router and the service so the ~17-field character payload is no longer spelled
    out four times.

    Distinct from ``CharacterCreate``/``CharacterUpdate``: over multipart the list
    fields arrive as JSON *strings* (the service parses them) and every field is
    optional so the same shape serves a partial update. Deliberately carries **no**
    ``UploadFile`` — the avatar rides on the router-only ``CharacterFormPayload``
    (see router.py), keeping FastAPI transport types out of the service layer.
    """

    name: str | None = None
    description: str | None = None
    personality: str | None = None
    first_message: str | None = None
    example_dialogues: str | None = None  # JSON string
    scenario: str | None = None
    post_history_instructions: str | None = None
    alternate_greetings: str | None = None  # JSON string
    tags: str | None = None  # JSON string
    gender: str | None = None
    custom_gender: str | None = None
    creator: str | None = None
    version: int | None = None
    system_prompt: str | None = None
    creator_notes: str | None = None
    species: str | None = None
    age: str | None = None


class CharacterResponse(CharacterBase, AvatarUrlMixin):
    """Schema for character responses"""

    avatar_resource: ClassVar[str] = "characters"

    id: str
    avatar: str | None
    avatar_large: str | None
    avatar_thumbnail: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MareDiagnostic(BaseModel):
    """Single schema or semantic lint finding."""

    severity: Literal["error", "warning"]
    code: str
    path: str
    message: str


class MareLintSummary(BaseModel):
    """Schema and semantic lint counts plus findings."""

    error_count: int
    warning_count: int
    diagnostics: list[MareDiagnostic]


class MareIntegritySummary(BaseModel):
    """Integrity hash, signature, and asset hash verification results."""

    hash_present: bool
    hash_valid: bool | None = None
    hash_value: str | None = None
    hash_error: str | None = None
    signature_present: bool
    signature_valid: bool | None = None
    key_id: str | None = None
    signature_error: str | None = None
    assets_valid: bool | None = None
    asset_errors: list[str] = Field(default_factory=list)


class MareInspectedItem(BaseModel):
    """Single ISO-BMFF item inside a compiled MARE AVIF container."""

    id: int
    item_type: str
    name: str
    content_type: str | None = None
    content_encoding: str | None = None
    bytes: int
    width: int | None = None
    height: int | None = None
    is_primary: bool
    is_image: bool
    hash: str


class MareInspectedFile(BaseModel):
    """Single file inside a raw MARE folder or AICC bundle."""

    path: str
    role: str
    bytes: int
    formatted: bool | None = None
    hash_status: str | None = None


class MarePngChunkSummary(BaseModel):
    """Single tEXt chunk present in a TavernCard PNG."""

    keyword: str
    bytes: int


class MareContainerSummary(BaseModel):
    """Container or package metadata summary."""

    primary_item_id: int | None = None
    card_item_id: int | None = None
    card_json_bytes: int | None = None
    card_compressed_bytes: int | None = None
    compression_ratio: float | None = None
    image_count: int
    items: list[MareInspectedItem] = Field(default_factory=list)
    files: list[MareInspectedFile] = Field(default_factory=list)
    png_chunks: list[MarePngChunkSummary] = Field(default_factory=list)


class MareFieldCoverage(BaseModel):
    """Structured extraction and section coverage summary."""

    display_name: str
    reference_token: str
    aliases: list[str] = Field(default_factory=list)
    actor_kind: str
    species: str | None = None
    gender: str | None = None
    age: str | None = None
    pronouns: str | None = None
    has_appearance: bool
    personality_facet_count: int
    used_personality_text_fallback: bool
    behavior_rule_count: int
    cast_count: int
    greeting_count: int
    dialogue_example_count: int
    dialogue_turn_count: int
    lore_entry_count: int
    has_system_prompt: bool
    has_post_history: bool
    has_depth_prompt: bool
    has_voice: bool
    has_content_rating: bool
    tag_count: int
    extension_keys: list[str] = Field(default_factory=list)
    asset_count: int
    unparsed_html_detected: bool


class MareMacroSummary(BaseModel):
    """Detected MARE `{macro}` and legacy `{{macro}}` occurrences."""

    mare_macros: dict[str, int] = Field(default_factory=dict)
    legacy_macros: dict[str, int] = Field(default_factory=dict)


class MareTokenEstimate(BaseModel):
    """Approximate per-section token counts (~4 chars/token)."""

    description: int
    personality: int
    backstory: int
    behavior_rules: int
    cast: int
    scenario: int
    greetings: int
    dialogue_examples: int
    prompt: int
    lore: int
    total_permanent: int
    total_all: int


class MareInspectionResponse(BaseModel):
    """Read-only deep inspection report for MARE or TavernCard inputs."""

    source_kind: str
    source_label: str | None = None
    detected_spec: str
    raw_bytes: int
    container: MareContainerSummary | None = None
    integrity: MareIntegritySummary
    lint: MareLintSummary
    conversion_warnings: list[str] = Field(default_factory=list)
    fields: MareFieldCoverage
    macros: MareMacroSummary
    tokens: MareTokenEstimate
    card: dict[str, Any]
    raw_source: dict[str, Any] | None = None


class MarePronounsInput(BaseModel):
    """Subject/object/possessive pronouns for `{char.pronoun.*}` templates."""

    subject: str
    object: str | None = None
    possessive: str | None = None
    reflexive: str | None = None


class MarePersonalityTraitInput(BaseModel):
    """Structured personality facet."""

    trait: str
    detail: str


class MareBehaviorRuleInput(BaseModel):
    """Optional trigger + behavior rule entry."""

    trigger: str | None = None
    rule: str


class MareGreetingInput(BaseModel):
    """Opening scene greeting."""

    id: str | None = None
    label: str | None = None
    content: str


class MareBuildRequest(BaseModel):
    """Structured input for creating/building a MARE 1.0 card via the API."""

    display_name: str = Field(..., min_length=1, max_length=200)
    reference_token: str | None = None
    aliases: list[str] = Field(default_factory=list)
    actor_kind: Literal["character", "narrator", "scenario", "entity"] = "character"
    pronouns: MarePronounsInput | None = None
    species: str | None = None
    gender: str | None = None
    custom_gender: str | None = None
    age: str | None = None
    tagline: str | None = None
    description: str = ""
    personality_text: str | None = None
    personality: list[MarePersonalityTraitInput] = Field(default_factory=list)
    backstory: str | None = None
    likes: list[str] = Field(default_factory=list)
    dislikes: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    fears: list[str] = Field(default_factory=list)
    flaws: list[str] = Field(default_factory=list)
    quirks: list[str] = Field(default_factory=list)
    abilities: list[str] = Field(default_factory=list)
    behavior_rules: list[MareBehaviorRuleInput] = Field(default_factory=list)
    voice_style: str | None = None
    scenario: str | None = None
    greetings: list[MareGreetingInput | str] = Field(default_factory=list)
    dialogue_examples: list[dict[str, Any]] = Field(default_factory=list)
    cast: list[dict[str, Any]] = Field(default_factory=list)
    system_prompt: str | None = None
    post_history: str | None = None
    depth_prompt_text: str | None = None
    depth_prompt_depth: int = 4
    depth_prompt_role: Literal["system", "user", "assistant"] = "system"
    lore_entries: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    content_rating: str | None = None
    creator: str = "unknown"
    license: str = "LicenseRef-private"
    version: str | None = None
    notes: str | None = None
