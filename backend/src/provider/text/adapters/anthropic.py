"""Anthropic Messages API adapter."""

from typing import Any

from src.provider.text.adapters.base import (
    CompletionResponse,
    ProviderAdapter,
    StreamChunk,
    TokenUsage,
    parse_sse_json,
)

_STOP_REASON_MAP: dict[str, str] = {
    "end_turn": "stop",
    "max_tokens": "length",
    "stop_sequence": "stop",
    "tool_use": "tool_calls",
    # Claude 4.x can end a turn with a safety refusal; normalize it like other
    # providers' filter terminals so the completion classifier catches it.
    "refusal": "content_filter",
}

_ANTHROPIC_VERSION = "2023-06-01"


def _partition_messages(messages: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Split leading system scaffolding from conversational turns.

    Only the *leading run* of system messages goes into the cached system block.
    A system message after the first user/assistant turn (RAG post-history,
    post_history_instructions, depth injections) is converted in place to a
    user turn — Anthropic's messages array only allows user/assistant, and
    hoisting them into the system block both poisons the cache and silently
    reorders them.
    """
    system_parts: list[str] = []
    chat_messages: list[dict[str, Any]] = []
    seen_non_system = False
    for msg in messages:
        if msg.get("role") == "system":
            if not seen_non_system:
                system_parts.append(msg.get("content", ""))
            else:
                chat_messages.append(
                    {"role": "user", "content": f"[System note]\n{msg.get('content', '')}"}
                )
        else:
            seen_non_system = True
            chat_messages.append({"role": msg["role"], "content": msg.get("content", "")})
    return system_parts, chat_messages


def _merge_consecutive_roles(chat_messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge consecutive same-role messages to satisfy Anthropic's alternation rule.

    The system→user conversion above can place a [System note] user turn right
    after a user history message.
    """
    merged: list[dict[str, Any]] = []
    for msg in chat_messages:
        if merged and merged[-1]["role"] == msg["role"]:
            merged[-1]["content"] = f"{merged[-1]['content']}\n\n{msg['content']}"
        else:
            merged.append({"role": msg["role"], "content": msg["content"]})
    return merged


def _apply_cache_breakpoints(
    payload: dict[str, Any],
    system_parts: list[str],
    chat_messages: list[dict[str, Any]],
) -> None:
    """Attach ephemeral prompt-cache breakpoints to system scaffolding and last turn.

    Two breakpoints total (system + last message) — well under Anthropic's limit
    of 4. On the next turn the prior turns are a cache read; with block-chunked
    eviction the window is stable between evictions.
    """
    if system_parts:
        payload["system"] = [
            {
                "type": "text",
                "text": "\n\n".join(system_parts),
                "cache_control": {"type": "ephemeral"},
            }
        ]
    if chat_messages:
        last = chat_messages[-1]
        chat_messages[-1] = {
            "role": last["role"],
            "content": [
                {
                    "type": "text",
                    "text": last["content"],
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        }


def _apply_sampling_params(payload: dict[str, Any], parameters: dict[str, Any]) -> None:
    """Map Anthropic token/sampling fields onto the request payload."""
    # max_tokens is required by Anthropic.
    payload["max_tokens"] = parameters.get("max_tokens", 4096)

    # temperature and top_p are mutually exclusive on Claude 4.x (sending both
    # 400s). Prefer temperature; only fall back to top_p when temperature is unset.
    temp = parameters.get("temperature")
    top_p = parameters.get("top_p")
    if temp is not None:
        payload["temperature"] = min(float(temp), 1.0)
    elif top_p is not None:
        payload["top_p"] = top_p

    top_k = parameters.get("top_k")
    if top_k is not None:
        payload["top_k"] = top_k

    stop_sequences = parameters.get("stop_sequences")
    if stop_sequences:
        payload["stop_sequences"] = stop_sequences


def _apply_thinking_and_metadata(payload: dict[str, Any], parameters: dict[str, Any]) -> None:
    """Forward explicit thinking config, adaptive-thinking effort, and metadata."""
    # Forward any explicit thinking mode (enabled/disabled, and the adaptive
    # mode used by the newer tiers) — not just "enabled".
    thinking = parameters.get("thinking")
    if isinstance(thinking, dict) and thinking.get("type"):
        payload["thinking"] = thinking

    # Adaptive-thinking effort (Opus 4.5+/Sonnet 5/Fable) rides on
    # output_config.effort, gated by the effort beta header in build_headers.
    effort = parameters.get("effort")
    if effort is not None:
        payload["output_config"] = {"effort": effort}

    metadata = parameters.get("metadata")
    if isinstance(metadata, dict) and metadata:
        payload["metadata"] = metadata


def _apply_minimize_reasoning(payload: dict[str, Any], model: str) -> None:
    """Disable thinking for auxiliary calls, overriding forwarded thinking config."""
    if model.startswith("claude-sonnet-5-5"):
        # Sonnet 5.5 rejects disabled; between_tools is its chat-only mode.
        payload["thinking"] = {"type": "between_tools"}
        payload["output_config"] = {"effort": "low"}
    else:
        payload["thinking"] = {"type": "disabled"}
        payload.pop("output_config", None)


class AnthropicAdapter(ProviderAdapter):
    """Adapter for the Anthropic Messages API."""

    def build_url(
        self,
        base_url: str,
        model: str,
        stream: bool,
        api_key: str | None = None,
    ) -> str:
        return f"{base_url}/messages"

    def build_headers(self, api_key: str | None) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["x-api-key"] = api_key
        headers["anthropic-version"] = _ANTHROPIC_VERSION
        # prompt-caching is GA but the header is still accepted; effort gates the
        # output_config.effort adaptive-thinking control on Opus 4.5+.
        headers["anthropic-beta"] = "prompt-caching-2024-07-31,effort-2025-11-24"
        return headers

    def build_payload(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool,
        parameters: dict[str, Any],
        minimize_reasoning: bool = False,
    ) -> dict[str, Any]:
        system_parts, chat_messages = _partition_messages(messages)
        chat_messages = _merge_consecutive_roles(chat_messages)

        payload: dict[str, Any] = {"model": model, "messages": chat_messages}
        _apply_cache_breakpoints(payload, system_parts, chat_messages)

        if stream:
            payload["stream"] = True

        _apply_sampling_params(payload, parameters)
        _apply_thinking_and_metadata(payload, parameters)
        if minimize_reasoning:
            _apply_minimize_reasoning(payload, model)

        return payload

    def parse_response(self, data: dict[str, Any]) -> CompletionResponse:
        content_blocks = data.get("content", [])
        text_parts = [
            block.get("text", "") for block in content_blocks if block.get("type") == "text"
        ]
        content = "".join(text_parts)

        # Extract thinking content from thinking blocks
        thinking_parts = [
            block.get("thinking", "") for block in content_blocks if block.get("type") == "thinking"
        ]
        reasoning = "".join(thinking_parts) or None

        raw_reason: str = data.get("stop_reason") or "end_turn"
        finish_reason = _STOP_REASON_MAP.get(raw_reason, raw_reason)

        usage_data = data.get("usage", {})

        return CompletionResponse(
            content=content,
            finish_reason=finish_reason,
            usage=TokenUsage(
                input_tokens=usage_data.get("input_tokens", 0),
                output_tokens=usage_data.get("output_tokens", 0),
                total_tokens=(
                    usage_data.get("input_tokens", 0) + usage_data.get("output_tokens", 0)
                ),
                cache_read_tokens=usage_data.get("cache_read_input_tokens", 0),
                cache_creation_tokens=usage_data.get("cache_creation_input_tokens", 0),
            ),
            reasoning=reasoning,
            raw=data,
        )

    def parse_stream_line(self, line: str) -> StreamChunk | None:
        if not line.startswith("data: "):
            return None

        data = parse_sse_json(line[6:], provider_name="Anthropic")
        event_type = data.get("type")

        if event_type == "message_start":
            u = data.get("message", {}).get("usage", {})
            if u:
                return StreamChunk(
                    usage=TokenUsage(
                        input_tokens=u.get("input_tokens", 0),
                        cache_read_tokens=u.get("cache_read_input_tokens", 0),
                        cache_creation_tokens=u.get("cache_creation_input_tokens", 0),
                    )
                )
            return None

        if event_type == "content_block_delta":
            delta = data.get("delta", {})
            delta_type = delta.get("type")
            if delta_type == "text_delta":
                return StreamChunk(content=delta.get("text"))
            if delta_type == "thinking_delta":
                return StreamChunk(reasoning=delta.get("thinking"))
            return None

        if event_type == "message_delta":
            delta = data.get("delta", {})
            raw_reason = delta.get("stop_reason", "end_turn")
            finish_reason = _STOP_REASON_MAP.get(raw_reason, raw_reason)
            usage_data = data.get("usage", {})
            usage = None
            if usage_data:
                usage = TokenUsage(output_tokens=usage_data.get("output_tokens", 0))
            return StreamChunk(finish_reason=finish_reason, usage=usage)

        if event_type == "message_stop":
            # Terminal event only — keep message_delta's original stop_reason.
            return StreamChunk(is_terminal=True)

        return None

    def get_timeout(self, model: str) -> float:
        return 120.0
