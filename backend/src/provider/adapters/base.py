"""Canonical types and abstract base for provider adapters."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.core.exceptions import ProviderException, ProviderStreamInterruptedError


@dataclass
class TokenUsage:
    """Normalized token usage across all providers."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0

    def merge(self, other: TokenUsage | None) -> TokenUsage:
        """Merge another usage into this one, taking the max of each field.

        Providers split usage across stream chunks (Anthropic: ``message_start``
        carries input + cache, ``message_delta`` carries output). Merging by max
        avoids clobbering earlier fields when a later chunk only carries a subset.
        """
        if other is None:
            return self
        return TokenUsage(
            input_tokens=max(self.input_tokens, other.input_tokens),
            output_tokens=max(self.output_tokens, other.output_tokens),
            total_tokens=max(self.total_tokens, other.total_tokens),
            cache_read_tokens=max(self.cache_read_tokens, other.cache_read_tokens),
            cache_creation_tokens=max(self.cache_creation_tokens, other.cache_creation_tokens),
        )


@dataclass
class CompletionResponse:
    """Normalized non-streaming completion response."""

    content: str
    finish_reason: str
    usage: TokenUsage
    reasoning: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class StreamChunk:
    """Single chunk from a streaming completion response.

    ``finish_reason`` reports the model's stop reason (e.g. ``stop``, ``length``,
    ``content_filter``); ``is_terminal`` marks the protocol's actual end-of-stream
    event so the gateway drains trailing usage frames before closing.
    """

    content: str | None = None
    reasoning: str | None = None
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    is_terminal: bool = False


def parse_sse_json(data_str: str, *, provider_name: str) -> dict[str, Any]:
    """Decode an SSE JSON payload and raise typed errors on bad or error frames."""
    try:
        parsed = json.loads(data_str)
    except json.JSONDecodeError as exc:
        raise ProviderStreamInterruptedError(
            f"Malformed stream frame from {provider_name}."
        ) from exc

    if not isinstance(parsed, dict):
        raise ProviderStreamInterruptedError(f"Unexpected stream frame from {provider_name}.")

    error = parsed.get("error")
    if error:
        if isinstance(error, dict):
            msg = str(error.get("message") or error.get("type") or error)
        else:
            msg = str(error)
        raise ProviderException(f"{provider_name} stream error: {msg}", detail=error)

    return parsed


class ProviderAdapter(ABC):
    """
    Transforms requests/responses between canonical format and a provider's native API.

    Adapters are stateless data transformers — they do not make HTTP calls.
    The ProviderGateway owns the httpx client, timeouts, and error handling.
    """

    @abstractmethod
    def build_url(
        self,
        base_url: str,
        model: str,
        stream: bool,
        api_key: str | None = None,
    ) -> str:
        """Build the full request URL for this provider."""
        ...

    @abstractmethod
    def build_headers(self, api_key: str | None) -> dict[str, str]:
        """Build request headers (auth, content-type, version headers)."""
        ...

    def extra_headers(self, session_id: str | None = None) -> dict[str, str]:
        """Return optional per-request headers (e.g. session routing hints)."""
        return {}

    @abstractmethod
    def build_payload(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool,
        parameters: dict[str, Any],
        minimize_reasoning: bool = False,
    ) -> dict[str, Any]:
        """
        Convert canonical messages + parameters into the provider's request body.

        `messages` is in OpenAI format (list of {role, content} dicts).
        `parameters` is the merged dict from ModelFamily defaults + Model overrides.
        Each adapter selectively extracts the parameters it understands.

        `minimize_reasoning` requests that reasoning/thinking be turned off for this
        call (throwaway auxiliary generations). Each adapter translates that intent
        into its own transport's mechanism; the caller only sets it for families
        whose reasoning is actually controllable.
        """
        ...

    @abstractmethod
    def parse_response(self, data: dict[str, Any]) -> CompletionResponse:
        """Parse the provider's JSON response into a canonical CompletionResponse."""
        ...

    @abstractmethod
    def parse_stream_line(self, line: str) -> StreamChunk | None:
        """
        Parse a single SSE line into a StreamChunk.

        Returns None for lines that should be skipped (event: headers, pings,
        non-content payloads). Returns a StreamChunk with finish_reason set
        to signal end of stream.
        """
        ...

    def get_timeout(self, model: str) -> float:
        """Return the HTTP timeout in seconds for this model."""
        return 120.0
