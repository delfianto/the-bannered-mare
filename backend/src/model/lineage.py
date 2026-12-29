"""Provider-independent slug derivation for canonical model identifiers.

Provider identifiers are spelled differently per provider (``deepseek/deepseek-v4-pro``
on OpenRouter, bare ``deepseek-v4-pro`` on OpenCode, ``llama3.1:8b`` on Ollama).
``normalize_slug`` strips vendor prefixes and known cloud routing suffixes
(``:free``, ``:nitro``, etc.) while keeping local size/quantization tags such as
Ollama's ``:8b`` and ``:70b`` distinct.
"""

_ROUTING_SUFFIXES = frozenset(
    {
        "free",
        "nitro",
        "floor",
        "extended",
        "online",
        "exacto",
        "thinking",
        "beta",
    }
)


def normalize_slug(model_identifier: str) -> str:
    """Drop vendor prefix and known routing suffix, preserving local size tags."""
    tail = model_identifier.rsplit("/", 1)[-1].strip().lower()
    if ":" in tail:
        base, suffix = tail.rsplit(":", 1)
        if suffix in _ROUTING_SUFFIXES:
            tail = base
    return tail
