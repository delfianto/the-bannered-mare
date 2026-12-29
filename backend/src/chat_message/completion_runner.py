"""Completion execution, normalization, and streaming event emission.

Owns the provider-facing execution loop shared by blocking JSON and streaming
SSE sends/regenerations, keeping ``ChatMessageService`` focused on orchestration.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from src.chat_message import gateway_factory, llm_audit
from src.chat_message.generation import GenerationCoordinator, GenerationPlan
from src.chat_message.models import Message
from src.chat_message.normalize import normalize_quotes, sanitize_narrative
from src.chat_message.schemas import StreamEvent
from src.core.exceptions import (
    ConflictError,
    ProviderException,
    ProviderStreamInterruptedError,
)
from src.core.logging.logger_config import get_logger
from src.core.tokenization import Tokenizer
from src.core.utils.reasoning import parse_reasoning_tags
from src.provider.text.adapters.base import StreamChunk, TokenUsage
from src.provider.text.completion_outcome import CompletionOutcome

logger = get_logger(__name__)

# User-facing explanation for a non-USABLE completion (empty/filtered/etc.), shown
# in place of a silent blank reply. USABLE never surfaces one.
_OUTCOME_MESSAGES: dict[CompletionOutcome, str] = {
    CompletionOutcome.FILTERED: (
        "The model declined to respond to this scene (content filter). Try rephrasing, "
        "or switch this chat to a less restrictive model."
    ),
    CompletionOutcome.TRUNCATED: (
        "The model hit its output limit before replying. Raise max tokens, or lower the "
        "reasoning effort for this model."
    ),
    CompletionOutcome.REASONING_ONLY: (
        "The model spent its entire budget reasoning without writing a reply. Raise max "
        "tokens so it has room to answer."
    ),
    CompletionOutcome.EMPTY: (
        "The model returned an empty response — some models do this as a soft content "
        "filter. Try regenerating, or switch models."
    ),
    CompletionOutcome.INTERRUPTED: (
        "The provider stream ended unexpectedly before finishing. Please retry."
    ),
}

# When the provider's real prompt size exceeds our pre-send estimate by more than
# this factor, our budgeting under-counted (wrong tokenizer / heuristic skew) and
# risks silent context overflow — worth a warning, not just the info-level drift.
_TOKEN_DRIFT_WARN_RATIO = 1.2


def outcome_message(outcome: CompletionOutcome) -> str:
    return _OUTCOME_MESSAGES.get(outcome, "The model returned no usable reply.")


async def close_async_iter(iterator: AsyncIterator[Any]) -> None:
    """Close an async iterator/generator if it exposes an async ``aclose`` method."""
    aclose = getattr(iterator, "aclose", None)
    if callable(aclose):
        result = aclose()
        if inspect.isawaitable(result):
            await result


def conflict_error_code(exc: ConflictError) -> str:
    if isinstance(exc.detail, dict) and isinstance(exc.detail.get("code"), str):
        return exc.detail["code"]
    return "conflict"


def log_token_budget(api_messages: list[dict[str, Any]], tokenizer: Tokenizer) -> int:
    """Log estimated prompt token count and return the total."""
    total = tokenizer.count_messages(api_messages)
    logger.info("prompt_token_estimate", estimated_tokens=total, message_count=len(api_messages))
    return total


def normalize_reply(
    content: str, reasoning: str | None, usage: TokenUsage | None, tokenizer: Tokenizer
) -> tuple[str, str | None, int]:
    """Post-process a reply: split think-tags when the API didn't supply reasoning,
    strip leaked HTML/graphics, and count narrative tokens with the active tokenizer
    (not provider output billing tokens, which can include reasoning overhead)."""
    if not reasoning:
        content, reasoning = parse_reasoning_tags(content)
    content = sanitize_narrative(content)
    del usage
    return content, reasoning, tokenizer.count(content)


def _log_usage_drift(estimated_tokens: int | None, usage: TokenUsage | None) -> None:
    if estimated_tokens is None or usage is None:
        return
    actual = usage.input_tokens
    if actual:
        logger.info("token_drift", estimated=estimated_tokens, actual=actual)
        if estimated_tokens and actual > estimated_tokens * _TOKEN_DRIFT_WARN_RATIO:
            logger.warning("token_estimate_underrun", estimated=estimated_tokens, actual=actual)
    if usage.cache_read_tokens:
        logger.info(
            "prompt_cache_hit",
            cached_tokens=usage.cache_read_tokens,
            created_tokens=usage.cache_creation_tokens,
        )


async def run_blocking_completion(
    *,
    coordinator: GenerationCoordinator,
    plan: GenerationPlan,
    api_messages: list[dict[str, Any]],
    vectorize: Callable[[Message], Awaitable[None]],
    estimated_tokens: int | None = None,
) -> Message:
    """Execute a non-streaming completion from a detached plan and finalize atomically."""
    gateway = gateway_factory.build_gateway(plan.chat)
    start = time.perf_counter()
    try:
        response = await gateway.chat_completion(api_messages)
    except Exception as e:
        await llm_audit.audit_error(
            gateway=gateway,
            api_messages=api_messages,
            chat_id=plan.chat_id,
            start=start,
            error=e,
        )
        if isinstance(e, ProviderException):
            raise
        raise ProviderException("Error communicating with AI provider.") from e

    # Normalize before classifying so reasoning-only (<think>) and markup-only
    # replies that strip to empty are rejected instead of persisted blank.
    content, reasoning, token_count = normalize_reply(
        response.content, response.reasoning, response.usage, plan.tokenizer
    )
    outcome = await llm_audit.classify_and_audit(
        gateway=gateway,
        api_messages=api_messages,
        chat_id=plan.chat_id,
        start=start,
        content=content or None,
        reasoning=reasoning,
        finish_reason=response.finish_reason,
        usage=response.usage,
        raw=response.raw,
    )
    if outcome != CompletionOutcome.USABLE:
        raise ProviderException(outcome_message(outcome))

    _log_usage_drift(estimated_tokens, response.usage)
    stored = await coordinator.finalize_reply(
        plan, content=content, reasoning=reasoning, token_count=token_count
    )
    await vectorize(stored)
    return stored


def _usage_event(usage: TokenUsage) -> StreamEvent:
    return StreamEvent(
        type="usage",
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        total_tokens=usage.total_tokens,
        cache_read_tokens=usage.cache_read_tokens or None,
        cache_creation_tokens=usage.cache_creation_tokens or None,
    )


async def _classify_stream_outcome(
    *,
    gateway: Any,
    api_messages: list[dict[str, Any]],
    plan: GenerationPlan,
    start: float,
    full_content: str,
    full_reasoning: str,
    last_finish_reason: str | None,
    last_usage: TokenUsage | None,
    stream_complete: bool,
) -> tuple[CompletionOutcome, str, str | None, int]:
    content, reasoning, token_count = normalize_reply(
        full_content, full_reasoning or None, last_usage, plan.tokenizer
    )
    outcome = await llm_audit.classify_and_audit(
        gateway=gateway,
        api_messages=api_messages,
        chat_id=plan.chat_id,
        start=start,
        content=content or None,
        reasoning=reasoning,
        finish_reason=last_finish_reason,
        usage=last_usage,
        stream_complete=stream_complete,
    )
    return outcome, content, reasoning, token_count


@dataclass
class _StreamState:
    full_content: str = ""
    full_reasoning: str = ""
    last_usage: TokenUsage | None = None
    last_finish_reason: str | None = None
    saw_terminal: bool = False


def _apply_stream_chunk(state: _StreamState, chunk: StreamChunk) -> list[StreamEvent]:
    """Fold one provider chunk into stream state and return any events to emit."""
    events: list[StreamEvent] = []
    if chunk.content:
        state.full_content += chunk.content
        events.append(StreamEvent(type="text", content=normalize_quotes(chunk.content)))
    if chunk.reasoning:
        state.full_reasoning += chunk.reasoning
        events.append(StreamEvent(type="reasoning", content=chunk.reasoning))
    if chunk.usage:
        state.last_usage = state.last_usage.merge(chunk.usage) if state.last_usage else chunk.usage
    if chunk.finish_reason:
        state.last_finish_reason = chunk.finish_reason
    state.saw_terminal = state.saw_terminal or chunk.is_terminal
    return events


async def stream_completion(
    *,
    coordinator: GenerationCoordinator,
    plan: GenerationPlan,
    api_messages: list[dict[str, Any]],
    vectorize: Callable[[Message], Awaitable[None]],
) -> AsyncIterator[StreamEvent]:
    """Execute a streaming completion from a detached plan and finalize atomically."""
    yield StreamEvent(type="start", message_id=plan.message_id)

    state = _StreamState()
    gateway = gateway_factory.build_gateway(plan.chat)
    start = time.perf_counter()
    stream_iter = gateway.chat_completion_stream(api_messages)
    try:
        async for chunk in stream_iter:
            for event in _apply_stream_chunk(state, chunk):
                yield event

        outcome, content, reasoning, token_count = await _classify_stream_outcome(
            gateway=gateway,
            api_messages=api_messages,
            plan=plan,
            start=start,
            full_content=state.full_content,
            full_reasoning=state.full_reasoning,
            last_finish_reason=state.last_finish_reason,
            last_usage=state.last_usage,
            stream_complete=state.saw_terminal,
        )
        if outcome != CompletionOutcome.USABLE:
            yield StreamEvent(type="error", message=outcome_message(outcome), code=outcome.value)
            return

        stored = await coordinator.finalize_reply(
            plan, content=content, reasoning=reasoning, token_count=token_count
        )
        await vectorize(stored)

        if state.last_usage:
            yield _usage_event(state.last_usage)
        yield StreamEvent(type="done", finish_reason=state.last_finish_reason or "stop")

    except ConflictError as e:
        yield StreamEvent(type="error", message=str(e), code=conflict_error_code(e))
    except ProviderStreamInterruptedError as e:
        outcome, _, _, _ = await _classify_stream_outcome(
            gateway=gateway,
            api_messages=api_messages,
            plan=plan,
            start=start,
            full_content=state.full_content,
            full_reasoning=state.full_reasoning,
            last_finish_reason=state.last_finish_reason,
            last_usage=state.last_usage,
            stream_complete=False,
        )
        logger.warning("stream_interrupted", chat_id=plan.chat_id, error=str(e))
        yield StreamEvent(type="error", message=outcome_message(outcome), code=outcome.value)
    except Exception as e:
        await llm_audit.audit_error(
            gateway=gateway,
            api_messages=api_messages,
            chat_id=plan.chat_id,
            start=start,
            error=e,
        )
        logger.error(f"Error during streaming: {e!s}")
        message = str(e) if isinstance(e, ProviderException) else "An unexpected error occurred."
        yield StreamEvent(type="error", message=message, code=llm_audit.classify_error(e))
    finally:
        await close_async_iter(stream_iter)
