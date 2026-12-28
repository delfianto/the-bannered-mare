"""Focused tests for BE-04 full-prompt budgeting, turn pinning, and count validity."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session
from src.core.exceptions import ValidationError
from src.core.persistence.enums import InsertionPosition, MessageRole
from src.core.persistence.models import (
    DEFAULT_COMPONENT_ORDER,
    DEFAULT_COMPONENTS_ENABLED,
    ModelFamily,
)
from src.core.tokenization import get_tokenizer, narrative_digest
from src.lore.activation_engine import ActivatedEntry
from src.prompt_template.budgeting import (
    CONTEXT_SAFETY_MARGIN,
    DepthInjection,
    compute_eviction_cut,
    message_content_tokens,
    resolve_reserved_output,
)
from src.prompt_template.models import PromptTemplate
from src.prompt_template.prompt_builder import PromptBuilder
from src.prompt_template.repository import PromptTemplateRepository


def _family(
    context_window: int | None,
    *,
    family_id: str = "test/budget",
    parameters: dict[str, Any] | None = None,
    unsupported: list[str] | None = None,
) -> ModelFamily:
    return ModelFamily(
        name="Budget Family",
        family_identifier=family_id,
        provider_types=["openai"],
        parameters=parameters or {},
        unsupported_parameters=unsupported or [],
        extra_metadata={"context_window": context_window} if context_window else {},
    )


def _chat(
    *,
    family: ModelFamily | None = None,
    template: PromptTemplate | None = None,
    preset_params: dict[str, Any] | None = None,
    model_params: dict[str, Any] | None = None,
    system_prompt: str | None = None,
    description: str = "Hero",
) -> Any:
    character = MagicMock()
    character.id = "c1"
    character.name = "Alice"
    character.description = description
    character.personality = None
    character.scenario = None
    character.system_prompt = system_prompt
    character.example_dialogues = None
    character.post_history_instructions = None

    model = MagicMock()
    model.display_name = "Test Model"
    model.template = None
    model.model_family = family
    model.parameters = model_params or {}

    chat = MagicMock()
    chat.id = "ch1"
    chat.title = "Budget"
    chat.character = character
    chat.persona = None
    chat.model = model
    chat.template = template
    chat.preset = MagicMock(parameters=preset_params) if preset_params is not None else None
    return chat


def _template(**kwargs: Any) -> PromptTemplate:
    tpl = MagicMock(spec=PromptTemplate)
    tpl.system_template = kwargs.get("system_template", "You are {{char}}.")
    tpl.component_order = kwargs.get("component_order", list(DEFAULT_COMPONENT_ORDER))
    tpl.components_enabled = kwargs.get("components_enabled", dict(DEFAULT_COMPONENTS_ENABLED))
    tpl.max_history_tokens = kwargs.get("max_history_tokens")
    tpl.template_fragments = kwargs.get("template_fragments", [])
    return tpl


def _msg(
    role: MessageRole,
    content: str,
    *,
    token_count: int | None = None,
    tokenizer_name: str | None = None,
    content_hash: str | None = None,
) -> Any:
    m = MagicMock()
    m.role = role
    m.content = content
    m.token_count = token_count
    m.token_count_tokenizer = tokenizer_name
    m.token_count_hash = content_hash
    return m


def test_short_history_preserves_current_turn_instead_of_block_dropping_both() -> None:
    """With 2 messages and room for only the latest 1, block rounding must not drop both."""
    cut = compute_eviction_cut([10, 10], max_tokens=12, pinned_count=1)
    assert cut == 1


def test_reserved_output_respects_unsupported_parameters() -> None:
    family = _family(
        1000,
        parameters={"max_completion_tokens": {"type": "int", "default": 64}},
        unsupported=["max_tokens"],
    )
    chat = _chat(family=family, preset_params={"max_tokens": 500})
    assert resolve_reserved_output(chat) == 64


def test_stored_token_count_reused_only_for_matching_tokenizer_and_digest() -> None:
    tok = get_tokenizer(None)
    text = "A short RP turn."
    real = tok.count(text)

    # Matching tokenizer + digest -> trusted cached count (even if sentinel value differs).
    valid = _msg(
        MessageRole.USER,
        text,
        token_count=real,
        tokenizer_name=tok.name,
        content_hash=narrative_digest(text),
    )
    assert message_content_tokens(valid, tok) == real

    # Wrong tokenizer (model switch) -> recounts.
    switched = _msg(
        MessageRole.USER,
        text,
        token_count=9999,
        tokenizer_name="other:tokenizer",
        content_hash=narrative_digest(text),
    )
    assert message_content_tokens(switched, tok) == real

    # Mutated narrative (stale digest) -> recounts.
    mutated = _msg(
        MessageRole.USER,
        text + " Edited.",
        token_count=1,
        tokenizer_name=tok.name,
        content_hash=narrative_digest(text),
    )
    assert message_content_tokens(mutated, tok) == tok.count(text + " Edited.")


def test_prompt_builder_pins_current_turn_and_drops_rag_before_failing(db: Session) -> None:
    family = _family(120, parameters={"max_tokens": {"type": "int", "default": 10}})
    tok = get_tokenizer(family)
    tpl = _template(system_template="Sys.")
    chat = _chat(family=family, template=tpl, description="Short.")

    older = _msg(MessageRole.USER, " ".join(f"oldword{i}" for i in range(25)))
    current = _msg(MessageRole.USER, "current turn")
    rag = [MagicMock(content=" ".join(f"ragfact{i}" for i in range(60)))]

    builder = PromptBuilder(PromptTemplateRepository(db))
    result = builder.build_api_messages(chat, [older, current], rag_results=rag)
    contents = [m["content"] for m in result]

    assert "current turn" in contents
    assert not any("Relevant context" in c for c in contents)
    safe_limit = int(120 * CONTEXT_SAFETY_MARGIN) - 10
    assert tok.count_messages(result) <= safe_limit


def test_oversized_depth_and_fixed_instructions_raise_validation_error(db: Session) -> None:
    family = _family(100, parameters={"max_tokens": {"type": "int", "default": 20}})
    tpl = _template(system_template="You are {{char}}.")
    chat = _chat(family=family, template=tpl, description="Brief.")
    msgs = [_msg(MessageRole.USER, "hi")]
    big_depth = [
        ActivatedEntry(
            content="reminder " * 200,
            position=InsertionPosition.AT_DEPTH,
            depth=1,
            role="system",
            priority=100,
        )
    ]

    builder = PromptBuilder(PromptTemplateRepository(db))
    with pytest.raises(ValidationError, match="safe context window"):
        builder.build_api_messages(chat, msgs, activated_lore=big_depth)


def test_disabled_or_omitted_components_and_fallback_budget(db: Session) -> None:
    # A large fragment bound to a component omitted from component_order must not eat budget.
    frag = MagicMock()
    frag.position = "pre_history"
    frag.depth = None
    frag.fragment = MagicMock(content="unused " * 200)
    tpl = _template(
        component_order=["system_prompt", "chat_history"],
        components_enabled={**DEFAULT_COMPONENTS_ENABLED, "character_context": False},
        template_fragments=[frag],
    )
    family = _family(120, parameters={"max_tokens": {"type": "int", "default": 10}})
    chat = _chat(family=family, template=tpl, description="ignored " * 200)
    builder = PromptBuilder(PromptTemplateRepository(db))
    result = builder.build_api_messages(chat, [_msg(MessageRole.USER, "still fits")])
    assert any(m["content"] == "still fits" for m in result)

    # Fallback path (no template) also enforces the context budget.
    fallback_chat = _chat(family=family, template=None, description="huge " * 200)
    with pytest.raises(ValidationError, match="safe context window"):
        builder.build_api_messages(fallback_chat, [_msg(MessageRole.USER, "hello")])


def test_near_limit_auxiliary_instruction_is_counted_and_enforced(db: Session) -> None:
    family = _family(100, parameters={"max_tokens": {"type": "int", "default": 15}})
    tpl = _template(system_template="Sys.")
    chat = _chat(family=family, template=tpl, description="Short.")
    builder = PromptBuilder(PromptTemplateRepository(db))

    with pytest.raises(ValidationError, match="safe context window"):
        builder.build_api_messages(
            chat,
            [_msg(MessageRole.USER, "turn")],
            extra_instruction="directive " * 200,
        )

    # Compact depth check keeps helper directly exercised.
    tok = get_tokenizer(family)
    assert (
        tok.count_messages(
            builder.build_api_messages(
                chat,
                [_msg(MessageRole.USER, "turn")],
                extra_instruction="Keep it short.",
            )
        )
        <= int(100 * CONTEXT_SAFETY_MARGIN) - 15
    )
    _ = DepthInjection(content="x", depth=1, role="system")
