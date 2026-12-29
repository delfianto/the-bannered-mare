"""Pure prompt-budgeting, output-reservation, and block-eviction helpers (BE-04)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from src.core.exceptions import ValidationError
from src.core.tokenization import Tokenizer, narrative_digest
from src.core.tokenization.base import _ARRAY_OVERHEAD, _REPLY_PRIMING  # pyright: ignore[reportPrivateUsage]
from src.provider.text.parameters import resolve_effective_parameters

if TYPE_CHECKING:
    from src.chat_message.snapshot import ChatSnapshot, MessageSnapshot
    from src.chat_session.models import Chat
    from src.core.persistence.models import Message
    from src.model.capabilities import CapabilityProfile

# Eviction rounds dropped-count up to EVICTION_BLOCK for prefix/KV cache reuse —
# but ONLY when rounding preserves the pinned current/source turn.
EVICTION_BLOCK = 8

# Reserve headroom for minor tokenizer drift against provider billing counts.
CONTEXT_SAFETY_MARGIN = 0.9
DEFAULT_RESERVED_OUTPUT_TOKENS = 1024
DEFAULT_MAX_HISTORY_TOKENS = 4096
PER_MESSAGE_OVERHEAD = 3
_OUTPUT_TOKEN_KEYS = ("max_completion_tokens", "max_tokens", "max_output_tokens")
ARRAY_FRAMING_OVERHEAD = _ARRAY_OVERHEAD + _REPLY_PRIMING


@dataclass(frozen=True, slots=True)
class DepthInjection:
    """A snippet spliced into chat history at a given depth from the end."""

    content: str
    depth: int
    role: str


def resolve_reserved_output(chat: Chat | ChatSnapshot) -> int:
    """Output tokens reserved for the active route's effective parameters."""
    model = chat.model
    if model is not None:
        preset_params = chat.preset.parameters if chat.preset else None
        effective = resolve_effective_parameters(model, preset_params)
        for key in _OUTPUT_TOKEN_KEYS:
            value = effective.get(key)
            if isinstance(value, int) and value > 0:
                return value
    return DEFAULT_RESERVED_OUTPUT_TOKENS


def message_content_tokens(msg: Message | MessageSnapshot, tokenizer: Tokenizer) -> int:
    """Reuse a persisted count only if its tokenizer and narrative digest match."""
    cached = msg.token_count
    cached_tok = getattr(msg, "token_count_tokenizer", None)
    cached_hash = getattr(msg, "token_count_hash", None)
    if (
        isinstance(cached, int)
        and isinstance(cached_tok, str)
        and cached_tok == tokenizer.name
        and isinstance(cached_hash, str)
        and cached_hash == narrative_digest(msg.content)
    ):
        return cached
    return tokenizer.count(msg.content)


def count_message_entries(messages: Sequence[dict[str, Any]], tokenizer: Tokenizer) -> int:
    """Token cost of message entries (per-turn framing + content, no array framing)."""
    return sum(tokenizer.count(m.get("content", "")) + PER_MESSAGE_OVERHEAD for m in messages)


def count_depth_injections(
    depth_injections: Sequence[DepthInjection] | None, tokenizer: Tokenizer
) -> int:
    if not depth_injections:
        return 0
    return sum(tokenizer.count(d.content) + PER_MESSAGE_OVERHEAD for d in depth_injections)


def compute_history_budget(
    template_cap: int | None,
    capabilities: CapabilityProfile | None,
    *,
    non_history_tokens: int,
    reserved_output: int,
) -> int:
    """Available token budget for chat history (including framing & depth injections)."""
    context_window = capabilities.context_window if capabilities else None
    if context_window is None:
        return template_cap or DEFAULT_MAX_HISTORY_TOKENS
    safe_context = int(context_window * CONTEXT_SAFETY_MARGIN)
    budget = max(0, safe_context - reserved_output - non_history_tokens)
    return min(budget, template_cap) if template_cap else budget


def compute_eviction_cut(
    counts: Sequence[int],
    max_tokens: int,
    *,
    pinned_count: int = 1,
) -> int:
    """Drop the minimum oldest messages needed to fit ``max_tokens``.

    Never evicts the trailing ``pinned_count`` messages. Applies block rounding
    to ``EVICTION_BLOCK`` only when the rounded cut stays at or below ``max_cut``.
    """
    n = len(counts)
    if n == 0:
        return 0
    effective_pinned = max(0, min(pinned_count, n))
    max_cut = n - effective_pinned

    total = sum(counts)
    cut_min = 0
    while cut_min < max_cut and total > max_tokens:
        total -= counts[cut_min]
        cut_min += 1

    if cut_min == 0:
        return 0

    rounded = math.ceil(cut_min / EVICTION_BLOCK) * EVICTION_BLOCK
    if rounded <= max_cut:
        return rounded
    return cut_min


def build_history_with_depth(
    messages: Sequence[Message | MessageSnapshot],
    max_tokens: int,
    tokenizer: Tokenizer,
    depth_injections: Sequence[DepthInjection] | None = None,
    *,
    pinned_count: int = 1,
) -> list[dict[str, Any]]:
    """Trim oldest turns within ``max_tokens`` (accounting for depth injections) and splice."""
    counts = [message_content_tokens(msg, tokenizer) + PER_MESSAGE_OVERHEAD for msg in messages]
    depth_cost = count_depth_injections(depth_injections, tokenizer) if messages else 0
    history_cap = max(0, max_tokens - depth_cost)
    cut = compute_eviction_cut(counts, history_cap, pinned_count=pinned_count)

    history = [{"role": m.role.value, "content": m.content} for m in messages[cut:]]
    if depth_injections and history:
        for inj in sorted(depth_injections, key=lambda d: d.depth, reverse=True):
            insert_idx = max(0, len(history) - inj.depth)
            history.insert(insert_idx, {"role": inj.role, "content": inj.content})
    return history


def merge_trailing_instruction(
    api_messages: list[dict[str, Any]], instruction: str | None
) -> list[dict[str, Any]]:
    """Attach a final user instruction without violating role alternation."""
    if not instruction:
        return api_messages
    if api_messages and api_messages[-1].get("role") == "user":
        last = dict(api_messages[-1])
        last["content"] = f"{last['content']}\n\n{instruction}"
        return [*api_messages[:-1], last]
    return [*api_messages, {"role": "user", "content": instruction}]


def enforce_context_limit(
    api_messages: Sequence[dict[str, Any]],
    *,
    capabilities: CapabilityProfile | None,
    reserved_output: int,
    tokenizer: Tokenizer,
) -> int:
    """Count the assembled messages and raise an actionable ValidationError on overflow."""
    total_input = tokenizer.count_messages(list(api_messages))
    context_window = capabilities.context_window if capabilities else None
    if context_window is None:
        return total_input

    safe_context = int(context_window * CONTEXT_SAFETY_MARGIN)
    input_limit = safe_context - reserved_output
    if input_limit <= 0 or total_input > input_limit:
        raise ValidationError(
            f"Prompt ({total_input} tokens) plus reserved output ({reserved_output} tokens) "
            f"exceeds the safe context window ({safe_context} of {context_window} tokens) "
            "for this model. Shorten the system prompt, character card, or reminders, lower "
            "max output tokens, or switch to a larger-context model."
        )
    return total_input


def trim_rag_and_history_for_limit(
    *,
    messages: Sequence[Message | MessageSnapshot],
    depth_injections: Sequence[DepthInjection] | None,
    rag_messages: list[dict[str, Any]],
    fixed_tokens: int,
    extra_instruction_tokens: int,
    template_cap: int | None,
    capabilities: CapabilityProfile | None,
    reserved_output: int,
    tokenizer: Tokenizer,
    pinned_count: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select history and optional RAG context within the model's safe context window.

    Optional context is trimmed in order: older history first (preserving the pinned
    current turn), then optional RAG context if required inputs + pinned turn overflow.
    """
    non_history_with_rag = (
        ARRAY_FRAMING_OVERHEAD
        + fixed_tokens
        + extra_instruction_tokens
        + count_message_entries(rag_messages, tokenizer)
    )
    budget_with_rag = compute_history_budget(
        template_cap,
        capabilities,
        non_history_tokens=non_history_with_rag,
        reserved_output=reserved_output,
    )
    history = build_history_with_depth(
        messages,
        budget_with_rag,
        tokenizer,
        depth_injections,
        pinned_count=pinned_count,
    )

    context_window = capabilities.context_window if capabilities else None
    if context_window is not None and rag_messages:
        safe_context = int(context_window * CONTEXT_SAFETY_MARGIN)
        input_limit = safe_context - reserved_output
        total_with_rag = non_history_with_rag + count_message_entries(history, tokenizer)
        if total_with_rag > input_limit:
            # Drop optional retrieval context before failing required context + pinned turn.
            rag_messages = []
            non_history_without_rag = (
                ARRAY_FRAMING_OVERHEAD + fixed_tokens + extra_instruction_tokens
            )
            budget_without_rag = compute_history_budget(
                template_cap,
                capabilities,
                non_history_tokens=non_history_without_rag,
                reserved_output=reserved_output,
            )
            history = build_history_with_depth(
                messages,
                budget_without_rag,
                tokenizer,
                depth_injections,
                pinned_count=pinned_count,
            )

    return history, rag_messages
