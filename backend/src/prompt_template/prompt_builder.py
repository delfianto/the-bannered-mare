"Service for building LLM prompts using templates and context"

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from src.character.models import Character
from src.chat_message.snapshot import ChatSnapshot
from src.chat_session.models import Chat
from src.core.logging import get_logger
from src.core.persistence.enums import InsertionPosition
from src.core.persistence.models import Message
from src.core.tokenization import Tokenizer, get_tokenizer
from src.lore.activation_engine import ActivatedEntry
from src.persona.models import Persona
from src.prompt_template.budgeting import (
    CONTEXT_SAFETY_MARGIN,
    DEFAULT_MAX_HISTORY_TOKENS,
    DEFAULT_RESERVED_OUTPUT_TOKENS,
    EVICTION_BLOCK,
    PER_MESSAGE_OVERHEAD,
    DepthInjection,
    build_history_with_depth,
    compute_history_budget,
    count_message_entries,
    enforce_context_limit,
    merge_trailing_instruction,
    resolve_reserved_output,
    trim_rag_and_history_for_limit,
)
from src.prompt_template.models import PromptTemplate
from src.prompt_template.repository import PromptTemplateRepository
from src.templating import TemplateContext, TemplateService

if TYPE_CHECKING:
    from src.chat_message.snapshot import (
        CharacterSnapshot,
        MessageSnapshot,
        PersonaSnapshot,
        PromptTemplateSnapshot,
    )
    from src.model.capabilities import CapabilityProfile

logger = get_logger(__name__)

# Default depth (messages from the end) for at_depth fragments without an explicit depth.
DEFAULT_DEPTH = 4

# A card's example turn is labelled with the {{user}}:/{{char}}: macro convention
# (or this app's own "User:"/"Character:", round-tripped from the creator form) --
# never a colon-preceded literal name, so this stays a fixed pattern with no
# per-character interpolation.
_TURN_LABEL_RE = re.compile(
    r"(?:^|\n)\s*\{{0,2}\s*(user|char(?:acter)?)\s*\}{0,2}\s*:\s*",
    re.IGNORECASE,
)

_FRAGMENT_POSITIONS: dict[str, str] = {
    "system_prompt": "after_system",
    "example_dialogues": "pre_history",
    "chat_history": "post_history",
}


def _assemble_ordered_messages(
    template: PromptTemplate | PromptTemplateSnapshot,
    components: dict[str, list[dict[str, Any]]],
    fragments: dict[str, list[dict[str, Any]]],
    rag_messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    api_messages: list[dict[str, Any]] = []
    for component_name in template.component_order:
        if component_name == "rag_context":
            continue
        if template.components_enabled.get(component_name, True):
            api_messages.extend(components.get(component_name, []))
        if component_name == "chat_history":
            api_messages.extend(rag_messages)
        if component_name in _FRAGMENT_POSITIONS:
            api_messages.extend(fragments[_FRAGMENT_POSITIONS[component_name]])
    return api_messages


def _collect_fixed_messages(
    template: PromptTemplate | PromptTemplateSnapshot,
    components: dict[str, list[dict[str, Any]]],
    fragments: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    fixed: list[dict[str, Any]] = [
        m
        for name, msgs in components.items()
        if template.components_enabled.get(name, True)
        for m in msgs
    ]
    order_set = set(template.component_order)
    for comp_name, slot in _FRAGMENT_POSITIONS.items():
        if comp_name in order_set:
            fixed.extend(fragments[slot])
    return fixed


_PER_MESSAGE_OVERHEAD = PER_MESSAGE_OVERHEAD
__all__ = [
    "CONTEXT_SAFETY_MARGIN",
    "DEFAULT_MAX_HISTORY_TOKENS",
    "DEFAULT_RESERVED_OUTPUT_TOKENS",
    "EVICTION_BLOCK",
    "DepthInjection",
    "PromptBuilder",
]


class PromptBuilder:
    """Builder for constructing multi-component LLM prompts"""

    def __init__(
        self,
        template_repo: PromptTemplateRepository,
        template_service: TemplateService | None = None,
    ):
        self.template_repo = template_repo
        self.template_service = template_service or TemplateService()

    def load_default_template_and_release(self) -> PromptTemplate | None:
        """Load the default template and immediately release the sync read transaction."""
        try:
            template = self.template_repo.find_default()
            if template is not None:
                # Touch template_fragments + fragment before ending the transaction so
                # snapshot conversion never triggers a lazy load after rollback.
                for tf in template.template_fragments or []:
                    _ = tf.position, tf.depth
                    if tf.fragment is not None:
                        _ = tf.fragment.content
                _ = (
                    template.system_template,
                    template.components_enabled,
                    template.component_order,
                    template.max_history_tokens,
                )
                self.template_repo.db.expunge(template)
            return template
        finally:
            if self.template_repo.db.in_transaction():
                self.template_repo.db.rollback()

    def _resolve_template(
        self, chat: Chat | ChatSnapshot
    ) -> PromptTemplate | PromptTemplateSnapshot | None:
        template: PromptTemplate | PromptTemplateSnapshot | None = chat.template
        if not template and chat.model:
            template = chat.model.template
        if not template:
            template = (
                chat.fallback_template
                if isinstance(chat, ChatSnapshot)
                else self.template_repo.find_default()
            )
        return template

    def _build_components(
        self,
        chat: Chat | ChatSnapshot,
        template: PromptTemplate | PromptTemplateSnapshot,
        context: TemplateContext,
        lore_by_position: dict[InsertionPosition, list[ActivatedEntry]],
        persona: Persona | PersonaSnapshot | None,
    ) -> dict[str, list[dict[str, Any]]]:
        system_content = self._resolve_system_prompt(chat.character, template, context)
        return {
            "system_prompt": [{"role": "system", "content": system_content}],
            "world_lore_before_character": self._lore_to_messages(
                lore_by_position.get(InsertionPosition.BEFORE_CHARACTER, [])
            ),
            "character_context": self._build_character_context(chat.character, context),
            "world_lore_after_character": self._lore_to_messages(
                lore_by_position.get(InsertionPosition.AFTER_CHARACTER, [])
            ),
            "scenario": self._build_scenario(chat.character, context),
            "persona": self._build_persona_context(persona or chat.persona),
            "world_lore_before_examples": self._lore_to_messages(
                lore_by_position.get(InsertionPosition.BEFORE_EXAMPLES, [])
            ),
            "example_dialogues": self._build_example_dialogues(chat.character, context),
            "post_history_instructions": self._build_post_history_instructions(chat.character),
        }

    def _collect_depth_injections(
        self,
        template: PromptTemplate | PromptTemplateSnapshot,
        context: TemplateContext,
        lore_by_position: dict[InsertionPosition, list[ActivatedEntry]],
    ) -> list[DepthInjection]:
        """Combine at-depth lore entries and template fragments into one injection list."""
        injections = [
            DepthInjection(content=e.content, depth=e.depth, role=e.role)
            for e in lore_by_position.get(InsertionPosition.AT_DEPTH, [])
        ]
        injections.extend(self._build_depth_fragments(template, context))
        return injections

    def _resolve_history_and_rag(
        self,
        *,
        template: PromptTemplate | PromptTemplateSnapshot,
        messages: Sequence[Message | MessageSnapshot],
        depth_injections: list[DepthInjection],
        rag_messages: list[dict[str, Any]],
        fixed_messages: list[dict[str, Any]],
        extra_instruction: str | None,
        family: CapabilityProfile | None,
        reserved_output: int,
        tokenizer: Tokenizer,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Trim RAG and chat history together when history is enabled in the template."""
        if not template.components_enabled.get("chat_history", True):
            return [], rag_messages
        extra_tokens = (
            tokenizer.count(extra_instruction) + PER_MESSAGE_OVERHEAD if extra_instruction else 0
        )
        return trim_rag_and_history_for_limit(
            messages=messages,
            depth_injections=depth_injections,
            rag_messages=rag_messages,
            fixed_tokens=count_message_entries(fixed_messages, tokenizer),
            extra_instruction_tokens=extra_tokens,
            template_cap=template.max_history_tokens,
            capabilities=family,
            reserved_output=reserved_output,
            tokenizer=tokenizer,
            pinned_count=1 if messages else 0,
        )

    def build_api_messages(
        self,
        chat: Chat | ChatSnapshot,
        messages: Sequence[Message | MessageSnapshot],
        persona: Persona | PersonaSnapshot | None = None,
        activated_lore: list[ActivatedEntry] | None = None,
        rag_results: list[Any] | None = None,
        *,
        extra_instruction: str | None = None,
        enforce_limit: bool = True,
    ) -> list[dict[str, Any]]:
        """Build message array for API call based on chat context and template."""
        template = self._resolve_template(chat)
        if not template:
            return self._build_fallback_messages(
                chat,
                messages,
                extra_instruction=extra_instruction,
                enforce_limit=enforce_limit,
            )

        context = TemplateContext(
            character=chat.character,
            persona=persona or chat.persona,
            chat=chat,
        )
        lore_by_position = self._group_lore(activated_lore)
        depth_injections = self._collect_depth_injections(template, context, lore_by_position)

        capabilities = chat.model.resolved_capabilities if chat.model else None
        tokenizer = get_tokenizer(capabilities)
        reserved_output = resolve_reserved_output(chat)

        components = self._build_components(chat, template, context, lore_by_position, persona)
        fragments = {
            position: self._build_fragments(template, context, position)
            for position in set(_FRAGMENT_POSITIONS.values())
        }
        rag_messages = (
            self._build_rag_context(rag_results)
            if template.components_enabled.get("rag_context", True)
            else []
        )

        fixed_messages = _collect_fixed_messages(template, components, fragments)
        components["chat_history"], rag_messages = self._resolve_history_and_rag(
            template=template,
            messages=messages,
            depth_injections=depth_injections,
            rag_messages=rag_messages,
            fixed_messages=fixed_messages,
            extra_instruction=extra_instruction,
            family=capabilities,
            reserved_output=reserved_output,
            tokenizer=tokenizer,
        )

        api_messages = _assemble_ordered_messages(template, components, fragments, rag_messages)
        api_messages = merge_trailing_instruction(api_messages, extra_instruction)
        if enforce_limit:
            enforce_context_limit(
                api_messages,
                capabilities=capabilities,
                reserved_output=reserved_output,
                tokenizer=tokenizer,
            )
        return api_messages

    def _resolve_system_prompt(
        self,
        character: Character | CharacterSnapshot,
        template: PromptTemplate | PromptTemplateSnapshot,
        context: TemplateContext,
    ) -> str:
        """Resolve system prompt: character.system_prompt overrides template.system_template."""
        if character.system_prompt:
            return self.template_service.render(character.system_prompt, context)
        return self.template_service.render(template.system_template, context)

    def _build_fragments(
        self,
        template: PromptTemplate | PromptTemplateSnapshot,
        context: TemplateContext,
        position: str,
    ) -> list[dict[str, Any]]:
        """Render attached prompt fragments at a given injection position."""
        if not hasattr(template, "template_fragments") or not template.template_fragments:
            return []
        messages: list[dict[str, Any]] = []
        for tf in template.template_fragments:
            if tf.position == position:
                rendered = self.template_service.render(tf.fragment.content, context)
                if rendered.strip():
                    messages.append({"role": "system", "content": rendered})
        return messages

    def _build_depth_fragments(
        self,
        template: PromptTemplate | PromptTemplateSnapshot,
        context: TemplateContext,
    ) -> list[DepthInjection]:
        """Render `at_depth` prompt fragments (drift reminders) into depth injections."""
        if not getattr(template, "template_fragments", None):
            return []
        out: list[DepthInjection] = []
        for tf in template.template_fragments:
            if tf.position == "at_depth":
                rendered = self.template_service.render(tf.fragment.content, context)
                if rendered.strip():
                    out.append(
                        DepthInjection(
                            content=rendered,
                            depth=tf.depth or DEFAULT_DEPTH,
                            role="system",
                        )
                    )
        return out

    def _build_rag_context(self, results: list[Any] | None) -> list[dict[str, Any]]:
        """Build RAG context from retrieved chunks."""
        if not results:
            return []
        texts = [r.content if hasattr(r, "content") else str(r) for r in results]
        if not texts:
            return []
        context = "Relevant context from previous conversations and knowledge:\n" + "\n---\n".join(
            texts
        )
        return [{"role": "system", "content": context}]

    def _group_lore(
        self, entries: list[ActivatedEntry] | None
    ) -> dict[InsertionPosition, list[ActivatedEntry]]:
        """Group activated lore entries by insertion position."""
        grouped: dict[InsertionPosition, list[ActivatedEntry]] = {
            pos: [] for pos in InsertionPosition
        }
        if not entries:
            return grouped
        for entry in entries:
            grouped[entry.position].append(entry)
        return grouped

    def _lore_to_messages(self, entries: list[ActivatedEntry]) -> list[dict[str, Any]]:
        """Convert lore entries to API message dicts."""
        return [{"role": entry.role, "content": entry.content} for entry in entries]

    def _render_safe(self, text: str, context: TemplateContext, *, field_name: str) -> str:
        """Render a card-authored free-text field, falling back to the raw text on
        a render failure. Unlike a curated prompt template, this text comes from
        arbitrary imported cards -- it can contain brace sequences that look like
        but aren't valid Jinja -- and one malformed field must not break every
        message in the chat."""
        try:
            return self.template_service.render(text, context)
        except Exception:  # noqa: BLE001 — mirrors _seed_greeting: a malformed
            # card field must degrade to raw text, not break every message.
            logger.warning(
                "character_field_render_failed",
                field_name=field_name,
                character_id=context.character.id,
                exc_info=True,
            )
            return text

    def _build_character_context(
        self, character: Character | CharacterSnapshot, context: TemplateContext
    ) -> list[dict[str, Any]]:
        """Build character context (description, personality)"""
        content = []
        if character.description:
            content.append(
                f"Description: {self._render_safe(character.description, context, field_name='description')}"
            )
        if character.personality:
            content.append(
                f"Personality: {self._render_safe(character.personality, context, field_name='personality')}"
            )

        if not content:
            return []

        return [{"role": "system", "content": "\n".join(content)}]

    def _build_scenario(
        self, character: Character | CharacterSnapshot, context: TemplateContext
    ) -> list[dict[str, Any]]:
        """Build scenario context"""
        if not character.scenario:
            return []
        rendered = self._render_safe(character.scenario, context, field_name="scenario")
        return [{"role": "system", "content": f"Scenario: {rendered}"}]

    def _build_persona_context(
        self, persona: Persona | PersonaSnapshot | None
    ) -> list[dict[str, Any]]:
        """Build user persona context"""
        if not persona or not persona.description:
            return []
        return [{"role": "system", "content": f"User Persona: {persona.description}"}]

    def _split_dialogue_turns(self, text: str, character_name: str) -> list[dict[str, str]]:
        """Split one example-dialogue block into alternating user/assistant turns.

        Cards label each turn with {{user}}:/{{char}}: macros (or this app's own
        "User:"/"Character:", round-tripped from the creator form). A block with
        none of those has no reliable turn boundary, so it stays one message,
        attributed to the character only if it literally opens with their name --
        matching the pre-fix heuristic so genuinely unlabeled/freeform examples
        don't change behavior.
        """
        matches = list(_TURN_LABEL_RE.finditer(text))
        if not matches:
            role = "assistant" if text.startswith(f"{character_name}:") else "user"
            content = text.strip()
            return [{"role": role, "content": content}] if content else []

        turns: list[dict[str, str]] = []
        for i, m in enumerate(matches):
            role = "assistant" if m.group(1).lower().startswith("char") else "user"
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[m.end() : end].strip()
            if content:
                turns.append({"role": role, "content": content})
        return turns

    def _build_example_dialogues(
        self, character: Character | CharacterSnapshot, context: TemplateContext
    ) -> list[dict[str, Any]]:
        """Build example dialogues from character data, split into per-speaker
        turns and macro-rendered like every other character-authored field."""
        if not character.example_dialogues:
            return []

        messages: list[dict[str, Any]] = []
        for dialogue in character.example_dialogues:
            for turn in self._split_dialogue_turns(dialogue, character.name):
                rendered = self._render_safe(
                    turn["content"], context, field_name="example_dialogues"
                )
                messages.append({"role": turn["role"], "content": rendered})
        return messages

    @staticmethod
    def _count_message_tokens(messages: list[dict[str, Any]], tokenizer: Tokenizer) -> int:
        return count_message_entries(messages, tokenizer)

    @staticmethod
    def _reserved_output(chat: Chat | ChatSnapshot) -> int:
        return resolve_reserved_output(chat)

    @staticmethod
    def _history_budget(
        template: PromptTemplate | PromptTemplateSnapshot,
        family: CapabilityProfile | None,
        *,
        non_history_tokens: int,
        reserved_output: int,
    ) -> int:
        return compute_history_budget(
            template.max_history_tokens,
            family,
            non_history_tokens=non_history_tokens,
            reserved_output=reserved_output,
        )

    def _build_chat_history(
        self,
        messages: Sequence[Message | MessageSnapshot],
        max_tokens: int,
        family: CapabilityProfile | None = None,
        depth_injections: list[DepthInjection] | None = None,
    ) -> list[dict[str, Any]]:
        return build_history_with_depth(
            messages,
            max_tokens,
            get_tokenizer(family),
            depth_injections,
            pinned_count=1 if messages else 0,
        )

    def _build_post_history_instructions(
        self, character: Character | CharacterSnapshot
    ) -> list[dict[str, Any]]:
        """Build post-history instructions (jailbreaks, specific RP rules)"""
        if not character.post_history_instructions:
            return []
        return [{"role": "system", "content": character.post_history_instructions}]

    def _build_fallback_messages(
        self,
        chat: Chat | ChatSnapshot,
        messages: Sequence[Message | MessageSnapshot],
        *,
        extra_instruction: str | None = None,
        enforce_limit: bool = True,
    ) -> list[dict[str, Any]]:
        """Fallback message construction budgeted identically to the template path."""
        capabilities = chat.model.resolved_capabilities if chat.model else None
        tokenizer = get_tokenizer(capabilities)
        reserved_output = resolve_reserved_output(chat)

        char_ctx = f"You are {chat.character.name}."
        if chat.character.description:
            char_ctx += f" {chat.character.description}"
        fixed_messages: list[dict[str, Any]] = [{"role": "system", "content": char_ctx}]
        extra_tokens = (
            tokenizer.count(extra_instruction) + PER_MESSAGE_OVERHEAD if extra_instruction else 0
        )

        history, _ = trim_rag_and_history_for_limit(
            messages=messages,
            depth_injections=None,
            rag_messages=[],
            fixed_tokens=count_message_entries(fixed_messages, tokenizer),
            extra_instruction_tokens=extra_tokens,
            template_cap=None,
            capabilities=capabilities,
            reserved_output=reserved_output,
            tokenizer=tokenizer,
            pinned_count=1 if messages else 0,
        )
        api_messages = merge_trailing_instruction([*fixed_messages, *history], extra_instruction)
        if enforce_limit:
            enforce_context_limit(
                api_messages,
                capabilities=capabilities,
                reserved_output=reserved_output,
                tokenizer=tokenizer,
            )
        return api_messages
