"""Provider-independent slug derivation for canonical model identifiers.

Provider identifiers are spelled differently per provider (``deepseek/deepseek-v4-pro``
on OpenRouter, bare ``deepseek-v4-pro`` on OpenCode, ``llama3.1:8b`` on Ollama).
``normalize_slug`` strips vendor prefixes and variant suffixes so routes from
different providers collapse onto one canonical model entry.
"""


def normalize_slug(model_identifier: str) -> str:
    """Drop any vendor prefix and variant suffix, lowercased."""
    tail = model_identifier.rsplit("/", 1)[-1]
    tail = tail.split(":", 1)[0]
    return tail.strip().lower()
