"""Google Gemini generateContent API adapter."""

from typing import Any
from urllib.parse import urlencode

from src.provider.text.adapters.base import (
    CompletionResponse,
    ProviderAdapter,
    StreamChunk,
    TokenUsage,
    parse_sse_json,
)

_FINISH_REASON_MAP: dict[str, str] = {
    "STOP": "stop",
    "MAX_TOKENS": "length",
    "SAFETY": "content_filter",
    "RECITATION": "content_filter",
    "LANGUAGE": "content_filter",
    "BLOCKLIST": "content_filter",
    "PROHIBITED_CONTENT": "content_filter",
    "SPII": "content_filter",
    "MALFORMED_FUNCTION_CALL": "stop",
}

# Parameters that map into generationConfig
_GENERATION_CONFIG_MAP: dict[str, str] = {
    "temperature": "temperature",
    "top_p": "topP",
    "top_k": "topK",
    "max_output_tokens": "maxOutputTokens",
    "stop_sequences": "stopSequences",
    "frequency_penalty": "frequencyPenalty",
    "presence_penalty": "presencePenalty",
    "seed": "seed",
}

_ROLE_MAP: dict[str, str] = {"assistant": "model", "user": "user"}


def _partition_messages(
    messages: list[dict[str, Any]],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Split system instructions from Gemini contents entries."""
    system_parts: list[str] = []
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            system_parts.append(content)
            continue
        contents.append({"role": _ROLE_MAP.get(role, role), "parts": [{"text": content}]})
    return system_parts, contents


def _build_thinking_config(
    model: str, parameters: dict[str, Any], minimize_reasoning: bool
) -> dict[str, Any]:
    """Build Gemini's mutually exclusive thinkingBudget / thinkingLevel config.

    2.5 uses thinkingBudget (int tokens) and 3.x uses thinkingLevel (enum);
    auxiliary calls minimize thinking via whichever control the family declares.
    """
    if minimize_reasoning:
        if "thinking_budget" in parameters:
            return {"thinkingBudget": 0}
        if model.startswith(("gemini-3.8", "gemini-4")):
            # These generations reject minimal; low is their lowest valid tier.
            return {"thinkingLevel": "low"}
        return {"thinkingLevel": "minimal"}

    thinking_config: dict[str, Any] = {}
    thinking_budget = parameters.get("thinking_budget")
    if thinking_budget is not None:
        thinking_config["thinkingBudget"] = thinking_budget
    thinking_level = parameters.get("thinking_level")
    if thinking_level is not None:
        thinking_config["thinkingLevel"] = thinking_level
    return thinking_config


def _build_generation_config(
    model: str, parameters: dict[str, Any], minimize_reasoning: bool
) -> dict[str, Any]:
    """Map provider parameters into Gemini's generationConfig payload."""
    generation_config: dict[str, Any] = {}
    for param_key, config_key in _GENERATION_CONFIG_MAP.items():
        value = parameters.get(param_key)
        if value is not None:
            generation_config[config_key] = value

    # max_tokens → maxOutputTokens fallback
    if "maxOutputTokens" not in generation_config and "max_tokens" in parameters:
        generation_config["maxOutputTokens"] = parameters["max_tokens"]

    thinking_config = _build_thinking_config(model, parameters, minimize_reasoning)
    if thinking_config:
        generation_config["thinkingConfig"] = thinking_config

    media_resolution = parameters.get("media_resolution")
    if media_resolution is not None:
        generation_config["mediaResolution"] = media_resolution

    return generation_config


def _extract_candidate_parts(parts: list[dict[str, Any]]) -> tuple[str, str]:
    """Separate normal text and thought parts from a Gemini candidate payload."""
    text_parts = [p.get("text", "") for p in parts if "text" in p and not p.get("thought")]
    # Gemini 2.5+ marks thinking parts with thought: true
    thought_parts = [p.get("text", "") for p in parts if p.get("thought")]
    return "".join(text_parts), "".join(thought_parts)


def _extract_usage(usage_data: dict[str, Any]) -> TokenUsage:
    """Convert Gemini usageMetadata into normalized TokenUsage."""
    return TokenUsage(
        input_tokens=usage_data.get("promptTokenCount", 0),
        output_tokens=usage_data.get("candidatesTokenCount", 0),
        total_tokens=usage_data.get("totalTokenCount", 0),
        cache_read_tokens=usage_data.get("cachedContentTokenCount", 0),
    )


def _parse_candidate_chunk(data: dict[str, Any], candidate: dict[str, Any]) -> StreamChunk | None:
    """Parse one streaming Gemini candidate frame into a StreamChunk."""
    parts = candidate.get("content", {}).get("parts", [])
    raw_content, raw_reasoning = _extract_candidate_parts(parts)
    content = raw_content or None
    reasoning = raw_reasoning or None

    raw_reason = candidate.get("finishReason")
    finish_reason = _FINISH_REASON_MAP.get(raw_reason, raw_reason.lower()) if raw_reason else None
    # Gemini completes in a single frame carrying finishReason + usageMetadata.
    is_terminal = bool(raw_reason)

    usage_data = data.get("usageMetadata")
    usage = _extract_usage(usage_data) if usage_data else None

    if content is None and reasoning is None and finish_reason is None and usage is None:
        return None

    return StreamChunk(
        content=content,
        reasoning=reasoning,
        finish_reason=finish_reason,
        usage=usage,
        is_terminal=is_terminal,
    )


class GeminiAdapter(ProviderAdapter):
    """Adapter for the Google Gemini generateContent API."""

    def build_url(
        self,
        base_url: str,
        model: str,
        stream: bool,
        api_key: str | None = None,
    ) -> str:
        base = base_url.rstrip("/")

        if stream:
            action = "streamGenerateContent"
            params: dict[str, str] = {"alt": "sse"}
        else:
            action = "generateContent"
            params = {}

        if api_key:
            params["key"] = api_key

        url = f"{base}/v1beta/models/{model}:{action}"
        if params:
            url = f"{url}?{urlencode(params)}"
        return url

    def build_headers(self, api_key: str | None) -> dict[str, str]:
        return {"Content-Type": "application/json"}

    def build_payload(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool,
        parameters: dict[str, Any],
        minimize_reasoning: bool = False,
    ) -> dict[str, Any]:
        system_parts, contents = _partition_messages(messages)
        payload: dict[str, Any] = {"contents": contents}

        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        generation_config = _build_generation_config(model, parameters, minimize_reasoning)
        if generation_config:
            payload["generationConfig"] = generation_config

        safety_settings = parameters.get("safety_settings")
        if safety_settings:
            payload["safetySettings"] = safety_settings

        return payload

    def parse_response(self, data: dict[str, Any]) -> CompletionResponse:
        candidates = data.get("candidates", [{}])
        candidate = candidates[0] if candidates else {}

        parts = candidate.get("content", {}).get("parts", [])
        content, raw_reasoning = _extract_candidate_parts(parts)
        reasoning = raw_reasoning or None

        # A prompt-level block yields no candidate at all — the reason lives under
        # promptFeedback.blockReason. Surface it as a filter terminal so it isn't
        # mistaken for a normal empty "STOP".
        block_reason = data.get("promptFeedback", {}).get("blockReason")
        if not candidate.get("finishReason") and block_reason:
            finish_reason = "content_filter"
        else:
            raw_reason: str = candidate.get("finishReason") or "STOP"
            finish_reason = _FINISH_REASON_MAP.get(raw_reason, raw_reason.lower())

        return CompletionResponse(
            content=content,
            finish_reason=finish_reason,
            usage=_extract_usage(data.get("usageMetadata", {})),
            reasoning=reasoning,
            raw=data,
        )

    def parse_stream_line(self, line: str) -> StreamChunk | None:
        if not line.startswith("data: "):
            return None

        data = parse_sse_json(line[6:], provider_name="Gemini")
        candidates = data.get("candidates", [])
        if not candidates:
            block_reason = (data.get("promptFeedback") or {}).get("blockReason")
            if block_reason:
                return StreamChunk(finish_reason="content_filter", is_terminal=True)
            return None

        return _parse_candidate_chunk(data, candidates[0])

    def get_timeout(self, model: str) -> float:
        # Argon reasoning requests can take several minutes, even without long decode.
        return 900.0 if model.startswith("gemini-4") else 120.0
