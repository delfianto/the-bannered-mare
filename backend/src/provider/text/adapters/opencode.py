"""OpenCode Go adapter — OpenAI-compatible gateway requiring session routing headers."""

import uuid

from src.provider.text.adapters.openai import OpenAIAdapter


class OpenCodeGoAdapter(OpenAIAdapter):
    """Adapter for OpenCode Go's OpenAI-compatible ``/chat/completions`` endpoint.

    OpenCode Go requires ``x-opencode-session`` on every request for session and
    cache routing (requests without it are rejected with HTTP 400). Uses the
    caller's chat session id when provided, otherwise generates a fresh UUID.
    """

    def extra_headers(self, session_id: str | None = None) -> dict[str, str]:
        return {"x-opencode-session": session_id or str(uuid.uuid4())}
