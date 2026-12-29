"""Optional TTL-cached lookup against the community ``models.dev`` JSON catalog.

Fills missing metadata (context window, output cap, vision, tool calling,
reasoning support) for providers whose ``/models`` endpoints return bare IDs
(OpenAI, Anthropic, OpenCode). Completely offline-safe: network errors or bad
payloads fall back to stale disk cache or ``None`` without interrupting sync.
"""

from __future__ import annotations

import contextlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from src.core.config import settings
from src.core.logging import get_logger
from src.core.persistence.enums import ProviderType

logger = get_logger(__name__)

_PROVIDER_KEY_MAP: dict[ProviderType, tuple[str, ...]] = {
    ProviderType.OPENAI: ("openai",),
    ProviderType.ANTHROPIC: ("anthropic",),
    ProviderType.GOOGLE: ("google",),
    ProviderType.XAI: ("xai",),
    ProviderType.OPENROUTER: ("openrouter",),
    ProviderType.OPENCODE: ("opencode", "anthropic", "openai", "google"),
    ProviderType.OPENCODE_GO: ("opencode", "deepseek", "moonshotai", "zhipuai", "minimax"),
}


@dataclass(frozen=True, slots=True)
class ModelsDevMetadata:
    """Normalized subset of a ``models.dev`` model entry."""

    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_vision: bool | None = None
    supports_reasoning: bool | None = None
    supports_tools: bool | None = None
    supports_temperature: bool | None = None


def _normalize_key(identifier: str) -> str:
    tail = identifier.rsplit("/", 1)[-1].split(":", 1)[0]
    return tail.strip().lower().replace(".", "-")


def _parse_entry(raw: dict[str, Any]) -> ModelsDevMetadata:
    raw_limit = raw.get("limit")
    limit: dict[str, Any] = raw_limit if isinstance(raw_limit, dict) else {}
    raw_modalities = raw.get("modalities")
    modalities: dict[str, Any] = raw_modalities if isinstance(raw_modalities, dict) else {}
    raw_input_mods = modalities.get("input")
    input_mods = raw_input_mods if isinstance(raw_input_mods, list) else None

    ctx = limit.get("context")
    out = limit.get("output")
    return ModelsDevMetadata(
        context_window=ctx if isinstance(ctx, int) and ctx > 0 else None,
        max_output_tokens=out if isinstance(out, int) and out > 0 else None,
        supports_vision=("image" in input_mods) if input_mods is not None else None,
        supports_reasoning=raw["reasoning"] if isinstance(raw.get("reasoning"), bool) else None,
        supports_tools=raw["tool_call"] if isinstance(raw.get("tool_call"), bool) else None,
        supports_temperature=(
            raw["temperature"] if isinstance(raw.get("temperature"), bool) else None
        ),
    )


def _index_catalog(payload: dict[str, Any]) -> dict[str, dict[str, ModelsDevMetadata]]:
    index: dict[str, dict[str, ModelsDevMetadata]] = {}
    for provider_key, provider_blob in payload.items():
        if not isinstance(provider_blob, dict):
            continue
        models = provider_blob.get("models")
        if not isinstance(models, dict):
            continue
        bucket: dict[str, ModelsDevMetadata] = {}
        for model_id, entry in models.items():
            if not isinstance(model_id, str) or not isinstance(entry, dict):
                continue
            parsed = _parse_entry(entry)
            bucket[model_id.lower()] = parsed
            bucket[_normalize_key(model_id)] = parsed
        if bucket:
            index[provider_key.lower()] = bucket
    return index


class ModelsDevCatalog:
    """In-memory + disk TTL cache for ``models.dev/api.json``."""

    def __init__(self, cache_path: Path | None = None) -> None:
        self._cache_path = cache_path
        self._fetched_at: float = 0.0
        self._index: dict[str, dict[str, ModelsDevMetadata]] = {}
        self._flat_index: dict[str, ModelsDevMetadata] = {}

    def _set_index(self, index: dict[str, dict[str, ModelsDevMetadata]]) -> None:
        self._index = index
        flat: dict[str, ModelsDevMetadata] = {}
        for bucket in index.values():
            for key, meta in bucket.items():
                flat.setdefault(key, meta)
        self._flat_index = flat
        self._fetched_at = time.monotonic()

    def _is_fresh(self) -> bool:
        return (
            bool(self._index)
            and (time.monotonic() - self._fetched_at) < settings.models_dev.ttl_seconds
        )

    def _read_disk(self) -> dict[str, Any] | None:
        if self._cache_path is None or not self._cache_path.exists():
            return None
        try:
            raw = json.loads(self._cache_path.read_text())
            return raw if isinstance(raw, dict) else None
        except OSError, ValueError:
            return None

    def _write_disk(self, payload: dict[str, Any]) -> None:
        if self._cache_path is None:
            return
        with contextlib.suppress(OSError):
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._cache_path.write_text(json.dumps(payload))

    def _load(self, *, force_refresh: bool = False) -> dict[str, dict[str, ModelsDevMetadata]]:
        if not settings.models_dev.enabled:
            return {}
        if not force_refresh and self._is_fresh():
            return self._index

        if not force_refresh and self._cache_path is not None and self._cache_path.exists():
            age = time.time() - self._cache_path.stat().st_mtime
            if age < settings.models_dev.ttl_seconds:
                disk = self._read_disk()
                if disk is not None:
                    self._set_index(_index_catalog(disk))
                    return self._index

        try:
            with httpx.Client(timeout=settings.models_dev.timeout_seconds) as client:
                resp = client.get(settings.models_dev.url)
                resp.raise_for_status()
                payload = resp.json()
            if isinstance(payload, dict):
                self._set_index(_index_catalog(payload))
                self._write_disk(payload)
                return self._index
        except Exception:
            logger.debug("models_dev_fetch_skipped", exc_info=True)

        if not self._index:
            disk = self._read_disk()
            if disk is not None:
                self._set_index(_index_catalog(disk))
        return self._index

    def lookup(
        self,
        provider_type: ProviderType,
        identifier: str,
        *,
        force_refresh: bool = False,
    ) -> ModelsDevMetadata | None:
        """Look up normalized metadata for ``(provider_type, identifier)``."""
        index = self._load(force_refresh=force_refresh)
        if not index:
            return None
        low_id = identifier.lower()
        norm_id = _normalize_key(identifier)
        for key in _PROVIDER_KEY_MAP.get(provider_type, ()):
            bucket = index.get(key)
            if bucket and (hit := bucket.get(low_id) or bucket.get(norm_id)):
                return hit
        # Fall back to the native vendor prefix inside an aggregator slug (e.g. anthropic/*).
        if "/" in low_id:
            vendor = low_id.split("/", 1)[0]
            bucket = index.get(vendor)
            if bucket and (hit := bucket.get(norm_id)):
                return hit
        # Custom OpenAI-compatible RP endpoints may serve bare IDs across vendors.
        if provider_type == ProviderType.CUSTOM:
            return self._flat_index.get(low_id) or self._flat_index.get(norm_id)
        return None


_catalog = ModelsDevCatalog(Path(settings.storage_path) / "models_dev_cache.json")


def get_models_dev_catalog() -> ModelsDevCatalog:
    """Return the process-wide ``models.dev`` catalog singleton."""
    return _catalog
