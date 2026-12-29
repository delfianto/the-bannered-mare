"""Arli AI adapter — OpenAI-compatible vLLM/hyperflare endpoint for RP finetunes."""

from typing import Any

from src.core.utils.provider_http import strip_v1_suffix
from src.provider.text.adapters.openai import OpenAIAdapter


class ArliAIAdapter(OpenAIAdapter):
    """Adapter for Arli AI's OpenAI-compatible ``/v1/chat/completions`` endpoint.

    Arli AI honors ``temperature``, ``top_p``, ``top_k``, ``min_p``,
    ``repetition_penalty``, ``presence_penalty``, ``frequency_penalty``, and
    ``reasoning_effort`` (including ``"none"``), plus its ``hide_thinking``
    extension to strip reasoning spans from the response. ``top_a`` is not part
    of its request schema, so drop it before dispatch.
    """

    def build_url(
        self,
        base_url: str,
        model: str,
        stream: bool,
        api_key: str | None = None,
    ) -> str:
        return f"{strip_v1_suffix(base_url)}/v1/chat/completions"

    def build_payload(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool,
        parameters: dict[str, Any],
        minimize_reasoning: bool = False,
    ) -> dict[str, Any]:
        payload = super().build_payload(messages, model, stream, parameters, minimize_reasoning)
        payload.pop("top_a", None)
        return payload

    def _disable_reasoning(self, payload: dict[str, Any]) -> None:
        super()._disable_reasoning(payload)
        payload["hide_thinking"] = True
