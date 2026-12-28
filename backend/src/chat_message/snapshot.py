"""Detached immutable snapshots for chat generation and auxiliary flows.

Materializes everything the prompt builder, tokenizer, transcript helpers, and
provider gateway read during a bounded database read phase so both sync and
async transactions can close before waiting on external LLM or embedding calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from src.core.persistence.enums import MessageRole, ProviderType, ReasoningMode

if TYPE_CHECKING:
    from src.chat_message.models import Message
    from src.chat_session.models import Chat
    from src.core.persistence.models import (
        Character,
        ModelFamily,
        ModelRegistry,
        ModelRoute,
        Persona,
        Preset,
        PromptTemplate,
        Provider,
    )


@dataclass(frozen=True, slots=True)
class ProviderSnapshot:
    """Provider settings resolved during the read phase (no live ORM access)."""

    id: str
    name: str
    provider_type: ProviderType
    enabled: bool
    base_url: str
    api_key: str | None
    api_key_configured: bool
    env_var_name: str | None

    def get_base_url(self) -> str:
        return self.base_url

    def get_api_key(self) -> str | None:
        return self.api_key

    def has_api_key(self) -> bool:
        return self.api_key_configured

    def get_env_var_name(self) -> str | None:
        return self.env_var_name


@dataclass(frozen=True, slots=True)
class RouteSnapshot:
    provider: ProviderSnapshot
    model_identifier: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class ModelFamilySnapshot:
    family_identifier: str
    name: str
    context_window: int | None
    parameters: dict[str, Any]
    unsupported_parameters: list[str]
    reasoning_mode: ReasoningMode
    extra_metadata: dict[str, Any]


@dataclass(frozen=True, slots=True)
class FragmentContentSnapshot:
    content: str


@dataclass(frozen=True, slots=True)
class TemplateFragmentSnapshot:
    position: str
    depth: int | None
    fragment: FragmentContentSnapshot


@dataclass(frozen=True, slots=True)
class PromptTemplateSnapshot:
    system_template: str
    components_enabled: dict[str, bool]
    component_order: list[str]
    max_history_tokens: int | None
    template_fragments: tuple[TemplateFragmentSnapshot, ...] = ()


@dataclass(frozen=True, slots=True)
class ModelSnapshot:
    id: str
    display_name: str
    parameters: dict[str, Any]
    enabled: bool
    model_family: ModelFamilySnapshot | None
    template: PromptTemplateSnapshot | None
    active_route: RouteSnapshot | None

    @property
    def provider_enabled(self) -> bool:
        from src.model.availability import is_route_chain_enabled

        return is_route_chain_enabled(self)


@dataclass(frozen=True, slots=True)
class CharacterSnapshot:
    id: str
    name: str
    description: str | None
    personality: str | None
    scenario: str | None
    system_prompt: str | None
    example_dialogues: tuple[str, ...]
    post_history_instructions: str | None
    first_message: str | None


@dataclass(frozen=True, slots=True)
class PersonaSnapshot:
    name: str
    description: str | None


@dataclass(frozen=True, slots=True)
class PresetSnapshot:
    parameters: dict[str, Any]


@dataclass(frozen=True, slots=True)
class MessageSnapshot:
    id: str
    role: MessageRole
    content: str
    token_count: int | None
    reasoning_content: str | None = None
    token_count_tokenizer: str | None = None
    token_count_hash: str | None = None
    content_revision: int = 1


@dataclass(frozen=True, slots=True)
class ChatSnapshot:
    id: str
    title: str | None
    character_id: str
    transcript_revision: int
    character: CharacterSnapshot
    persona: PersonaSnapshot | None
    template: PromptTemplateSnapshot | None
    model: ModelSnapshot | None
    task_model: ModelSnapshot | None
    preset: PresetSnapshot | None
    fallback_template: PromptTemplateSnapshot | None = field(default=None)


def snapshot_provider(provider: Provider) -> ProviderSnapshot:
    return ProviderSnapshot(
        id=provider.id,
        name=provider.name,
        provider_type=provider.provider_type,
        enabled=provider.enabled,
        base_url=provider.get_base_url(),
        api_key=provider.get_api_key(),
        api_key_configured=provider.has_api_key(),
        env_var_name=provider.get_env_var_name(),
    )


def snapshot_route(route: ModelRoute | None) -> RouteSnapshot | None:
    if route is None:
        return None
    return RouteSnapshot(
        provider=snapshot_provider(route.provider),
        model_identifier=route.model_identifier,
        enabled=route.enabled,
    )


def snapshot_family(family: ModelFamily | None) -> ModelFamilySnapshot | None:
    if family is None:
        return None
    return ModelFamilySnapshot(
        family_identifier=family.family_identifier,
        name=family.name,
        context_window=family.context_window,
        parameters=dict(family.parameters or {}),
        unsupported_parameters=list(family.unsupported_parameters or []),
        reasoning_mode=family.reasoning_mode,
        extra_metadata=dict(family.extra_metadata or {}),
    )


def snapshot_template(template: PromptTemplate | None) -> PromptTemplateSnapshot | None:
    if template is None:
        return None
    fragments = tuple(
        TemplateFragmentSnapshot(
            position=tf.position,
            depth=tf.depth,
            fragment=FragmentContentSnapshot(content=tf.fragment.content),
        )
        for tf in (template.template_fragments or [])
        if tf.fragment is not None
    )
    return PromptTemplateSnapshot(
        system_template=template.system_template,
        components_enabled=dict(template.components_enabled or {}),
        component_order=list(template.component_order or []),
        max_history_tokens=template.max_history_tokens,
        template_fragments=fragments,
    )


def snapshot_model(
    model: ModelRegistry | None, *, include_template: bool = True
) -> ModelSnapshot | None:
    if model is None:
        return None
    return ModelSnapshot(
        id=model.id,
        display_name=model.display_name,
        parameters=dict(model.parameters or {}),
        enabled=model.enabled,
        model_family=snapshot_family(model.model_family),
        template=snapshot_template(model.template) if include_template else None,
        active_route=snapshot_route(model.active_route),
    )


def snapshot_character(character: Character) -> CharacterSnapshot:
    return CharacterSnapshot(
        id=character.id,
        name=character.name,
        description=character.description,
        personality=character.personality,
        scenario=character.scenario,
        system_prompt=character.system_prompt,
        example_dialogues=tuple(character.example_dialogues or ()),
        post_history_instructions=character.post_history_instructions,
        first_message=character.first_message,
    )


def snapshot_persona(persona: Persona | None) -> PersonaSnapshot | None:
    if persona is None:
        return None
    return PersonaSnapshot(name=persona.name, description=persona.description)


def snapshot_preset(preset: Preset | None) -> PresetSnapshot | None:
    if preset is None:
        return None
    return PresetSnapshot(parameters=dict(preset.parameters or {}))


def snapshot_messages(messages: list[Message]) -> list[MessageSnapshot]:
    return [
        MessageSnapshot(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            token_count=msg.token_count,
            reasoning_content=msg.reasoning_content,
            token_count_tokenizer=msg.token_count_tokenizer,
            token_count_hash=msg.token_count_hash,
            content_revision=msg.content_revision,
        )
        for msg in messages
    ]


def snapshot_chat(
    chat: Chat, *, fallback_template: PromptTemplateSnapshot | None = None
) -> ChatSnapshot:
    return ChatSnapshot(
        id=chat.id,
        title=chat.title,
        character_id=chat.character_id,
        transcript_revision=chat.transcript_revision,
        character=snapshot_character(chat.character),
        persona=snapshot_persona(chat.persona),
        template=snapshot_template(chat.template),
        model=snapshot_model(chat.model, include_template=True),
        # Task models don't render prompts; skip template eager-load expectation.
        task_model=snapshot_model(chat.task_model, include_template=False),
        preset=snapshot_preset(chat.preset),
        fallback_template=fallback_template,
    )
