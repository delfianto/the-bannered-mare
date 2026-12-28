"""Embedding configuration identity, background task tracking, and recoverable reindexing."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

from src.core.config import settings
from src.core.logging.logger_config import get_logger

logger = get_logger(__name__)

# Keep strong references to background indexing tasks until completion.
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


def embedding_config_key(provider: str, model_name: str, dimensions: int) -> str:
    """Stable identifier distinguishing incompatible embedding spaces (even at equal dims)."""
    return f"{provider}:{model_name}:{dimensions}"


def active_embedding_config() -> tuple[str, str, int]:
    """Return ``(config_key, model_name, dimensions)`` from current settings."""
    emb = settings.rag.embedding
    return embedding_config_key(emb.provider, emb.model, emb.dimensions), emb.model, emb.dimensions


def schedule_index_task(coro: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
    """Schedule background indexing off the foreground response path."""
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return task


async def flush_index_tasks() -> None:
    """Await all currently scheduled background indexing tasks (used by tests/shutdown)."""
    while _BACKGROUND_TASKS:
        pending = list(_BACKGROUND_TASKS)
        await asyncio.gather(*pending, return_exceptions=True)
