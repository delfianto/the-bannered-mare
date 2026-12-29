"""Zero-seeding model capability archetypes and live metadata resolver.

Replaces the database ``model_families`` table and per-version fixture files with
a small set of stable wire-contract archetypes. Resolution order (later wins):

1. Inferred contract archetype (pattern rules on identifier / provider type).
2. Cached live / ``models.dev`` metadata persisted on ``model_registry.capabilities``.
3. User overrides persisted under ``model_registry.capabilities["overrides"]``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from src.core.persistence.enums import ReasoningMode
from src.model.parameter_definitions import (
    CLAUDE_ADAPTIVE_NO_SAMPLING_BASE,
    CLAUDE_ADAPTIVE_SAMPLING_BASE,
    CLAUDE_SAMPLING_BASE,
    GEMINI_BUDGET_SAMPLING,
    GEMINI_LEVEL_SAMPLING,
    OPEN_COMPAT_BASE,
    OPENAI_REJECTED_SAMPLERS,
    OPENAI_SAMPLING,
    OPENAI_THINKING_COMMON,
    REPEAT_PENALTY,
    XAI_BASE,
)

# Sampling knobs we can auto-mark unsupported when a provider reports
# ``supported_parameters`` explicitly (e.g. OpenRouter's /models endpoint).
_TRACKED_SAMPLERS: tuple[str, ...] = (
    "temperature",
    "top_p",
    "top_k",
    "min_p",
    "top_a",
    "frequency_penalty",
    "presence_penalty",
    "repetition_penalty",
)


@dataclass(frozen=True, slots=True)
class ContractArchetype:
    """Stable wire-level parameter contract shared across model generations."""

    archetype_id: str
    name: str
    vendor: str
    parameters: dict[str, Any]
    unsupported_parameters: tuple[str, ...] = ()
    reasoning_mode: ReasoningMode = ReasoningMode.NONE
    default_context_window: int | None = None
    default_max_output_tokens: int | None = None
    supports_vision: bool = False
    supports_function_calling: bool = True
    supports_prompt_caching: bool = False


@dataclass(frozen=True, slots=True)
class CapabilityProfile:
    """Resolved runtime capabilities for one canonical model (no ORM dependency)."""

    archetype: str
    name: str
    vendor: str
    parameters: dict[str, Any]
    unsupported_parameters: list[str]
    reasoning_mode: ReasoningMode
    context_window: int | None
    max_output_tokens: int | None
    supports_vision: bool
    supports_function_calling: bool
    supports_prompt_caching: bool
    tokenizer: dict[str, Any] | None = None
    metadata_source: str = "archetype"
    overrides: dict[str, Any] = field(default_factory=dict)

    @property
    def family_identifier(self) -> str:
        """Vendor-prefixed identifier used by tokenizer resolution and logs."""
        return self.archetype

    @property
    def extra_metadata(self) -> dict[str, Any]:
        """Structured metadata dictionary compatible with API/tokenizer callers."""
        meta: dict[str, Any] = {
            "archetype": self.archetype,
            "reasoning_mode": self.reasoning_mode.value,
            "context_window": self.context_window,
            "max_output_tokens": self.max_output_tokens,
            "supports_vision": self.supports_vision,
            "supports_function_calling": self.supports_function_calling,
            "supports_prompt_caching": self.supports_prompt_caching,
            "metadata_source": self.metadata_source,
        }
        if self.tokenizer:
            meta["tokenizer"] = self.tokenizer
        return meta

    def to_dict(self) -> dict[str, Any]:
        return {
            "archetype": self.archetype,
            "name": self.name,
            "vendor": self.vendor,
            "reasoning_mode": self.reasoning_mode.value,
            "context_window": self.context_window,
            "max_output_tokens": self.max_output_tokens,
            "unsupported_parameters": list(self.unsupported_parameters),
            "supports_vision": self.supports_vision,
            "supports_function_calling": self.supports_function_calling,
            "supports_prompt_caching": self.supports_prompt_caching,
            "tokenizer": self.tokenizer,
            "metadata_source": self.metadata_source,
            "parameters": self.parameters,
            "overrides": self.overrides,
        }


_ARCHETYPES: dict[str, ContractArchetype] = {
    "anthropic/adaptive-no-sampling": ContractArchetype(
        archetype_id="anthropic/adaptive-no-sampling",
        name="Claude (Adaptive, No Sampling)",
        vendor="anthropic",
        parameters={
            "max_tokens": {"type": "int", "default": 8192, "min_value": 1, "max_value": 128000},
            **CLAUDE_ADAPTIVE_NO_SAMPLING_BASE,
        },
        unsupported_parameters=("temperature", "top_p", "top_k", "budget_tokens"),
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=1_000_000,
        default_max_output_tokens=128_000,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "anthropic/adaptive-sampling": ContractArchetype(
        archetype_id="anthropic/adaptive-sampling",
        name="Claude (Adaptive)",
        vendor="anthropic",
        parameters={
            "max_tokens": {"type": "int", "default": 8192, "min_value": 1, "max_value": 64000},
            **CLAUDE_ADAPTIVE_SAMPLING_BASE,
        },
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=200_000,
        default_max_output_tokens=64_000,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "anthropic/sampling": ContractArchetype(
        archetype_id="anthropic/sampling",
        name="Claude (Sampling)",
        vendor="anthropic",
        parameters={
            "max_tokens": {"type": "int", "default": 4096, "min_value": 1, "max_value": 32768},
            **CLAUDE_SAMPLING_BASE,
        },
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=200_000,
        default_max_output_tokens=32_768,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "openai/reasoning": ContractArchetype(
        archetype_id="openai/reasoning",
        name="OpenAI (Reasoning)",
        vendor="openai",
        parameters={
            "max_completion_tokens": {
                "type": "int",
                "default": 8192,
                "min_value": 1,
                "max_value": 128000,
            },
            "reasoning_effort": {
                "type": "enum",
                "default": "low",
                "str_values": ["none", "minimal", "low", "medium", "high", "xhigh"],
            },
            "verbosity": {
                "type": "enum",
                "default": "medium",
                "str_values": ["low", "medium", "high"],
            },
            **OPENAI_THINKING_COMMON,
        },
        unsupported_parameters=("temperature", "top_p", *OPENAI_REJECTED_SAMPLERS),
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=200_000,
        default_max_output_tokens=100_000,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "openai/chat": ContractArchetype(
        archetype_id="openai/chat",
        name="OpenAI (Chat)",
        vendor="openai",
        parameters={
            "max_completion_tokens": {
                "type": "int",
                "default": 4096,
                "min_value": 1,
                "max_value": 32768,
            },
            **OPENAI_SAMPLING,
        },
        unsupported_parameters=tuple(OPENAI_REJECTED_SAMPLERS),
        reasoning_mode=ReasoningMode.NONE,
        default_context_window=128_000,
        default_max_output_tokens=16_384,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "google/gemini-level": ContractArchetype(
        archetype_id="google/gemini-level",
        name="Gemini (Thinking Level)",
        vendor="google",
        parameters={
            "max_output_tokens": {
                "type": "int",
                "default": 8192,
                "min_value": 1,
                "max_value": 65536,
            },
            "thinking_level": {
                "type": "enum",
                "default": "minimal",
                "str_values": ["minimal", "low", "medium", "high"],
            },
            "media_resolution": {
                "type": "enum",
                "default": "medium",
                "str_values": ["low", "medium", "high"],
            },
            **GEMINI_LEVEL_SAMPLING,
        },
        unsupported_parameters=("temperature", "top_p", "top_k", "thinking_budget"),
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=1_000_000,
        default_max_output_tokens=65_536,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "google/gemini-budget": ContractArchetype(
        archetype_id="google/gemini-budget",
        name="Gemini (Thinking Budget)",
        vendor="google",
        parameters={
            "max_output_tokens": {
                "type": "int",
                "default": 8192,
                "min_value": 1,
                "max_value": 65536,
            },
            "thinking_budget": {"type": "int", "default": -1, "min_value": -1, "max_value": 32768},
            **GEMINI_BUDGET_SAMPLING,
        },
        unsupported_parameters=("thinking_level",),
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=1_000_000,
        default_max_output_tokens=65_536,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "xai/grok": ContractArchetype(
        archetype_id="xai/grok",
        name="xAI Grok",
        vendor="xai",
        parameters={
            "max_completion_tokens": {
                "type": "int",
                "default": 4096,
                "min_value": 1,
                "max_value": 131072,
            },
            "reasoning_effort": {
                "type": "enum",
                "default": "low",
                "str_values": ["low", "medium", "high"],
            },
            **XAI_BASE,
        },
        unsupported_parameters=tuple(OPENAI_REJECTED_SAMPLERS),
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=256_000,
        default_max_output_tokens=65_536,
        supports_vision=True,
        supports_prompt_caching=True,
    ),
    "openweight/reasoning": ContractArchetype(
        archetype_id="openweight/reasoning",
        name="Open-Weight (Reasoning Optional)",
        vendor="openrouter",
        parameters={
            **OPEN_COMPAT_BASE,
            "reasoning_effort": {
                "type": "enum",
                "default": "low",
                "str_values": ["low", "medium", "high"],
            },
            "thinking": {
                "type": "object",
                "properties": {"type": {"type": "enum", "str_values": ["enabled", "disabled"]}},
            },
        },
        reasoning_mode=ReasoningMode.OPTIONAL,
        default_context_window=128_000,
        supports_prompt_caching=False,
    ),
    "local/chat": ContractArchetype(
        archetype_id="local/chat",
        name="Local / OpenAI-Compatible",
        vendor="meta",
        parameters={
            **OPEN_COMPAT_BASE,
            "repeat_penalty": REPEAT_PENALTY,
            "num_ctx": {"type": "int", "min_value": 512, "max_value": 131072},
        },
        reasoning_mode=ReasoningMode.NONE,
        supports_function_calling=False,
    ),
    "generic/chat": ContractArchetype(
        archetype_id="generic/chat",
        name="OpenAI-Compatible Chat",
        vendor="openrouter",
        parameters=dict(OPEN_COMPAT_BASE),
        reasoning_mode=ReasoningMode.NONE,
        default_context_window=128_000,
    ),
}

_VENDOR_RULES: tuple[tuple[str, str], ...] = (
    ("deepseek", "deepseek"),
    ("qwen", "qwen"),
    ("llama", "meta"),
    ("mistral", "mistral"),
    ("gemma", "google"),
    ("gemini", "google"),
    ("claude", "anthropic"),
    ("gpt", "openai"),
    ("grok", "xai"),
    ("glm", "zai"),
    ("kimi", "moonshot"),
    ("minimax", "minimax"),
    ("mimo", "xiaomi"),
)

_CLAUDE_NO_SAMPLING_RE = re.compile(
    r"claude-(?:opus-4-[789]|opus-[5-9]|fable|haiku-[5-9]|sonnet-[5-9])"
)
_CLAUDE_ADAPTIVE_RE = re.compile(r"claude-(?:opus|sonnet)-4-6")
_OPENAI_REASONING_RE = re.compile(
    r"(?:^|/)(?:o[1-9](?:[.-]|$)|gpt-5(?:\.\d+)?-(?:thinking|pro|codex)|gpt-5(?:\.\d+)?$)"
)
_GEMINI_BUDGET_RE = re.compile(r"gemini-2\.5")
_OPENWEIGHT_REASONING_RE = re.compile(r"deepseek|qwen3|glm-[456]|kimi|minimax-m[234]|mimo|r1")


def _infer_vendor(identifier: str, archetype_vendor: str) -> str:
    low = identifier.lower()
    for needle, vendor in _VENDOR_RULES:
        if needle in low:
            return vendor
    return archetype_vendor


def _infer_claude_archetype(low: str) -> ContractArchetype:
    if _CLAUDE_NO_SAMPLING_RE.search(low):
        return _ARCHETYPES["anthropic/adaptive-no-sampling"]
    if _CLAUDE_ADAPTIVE_RE.search(low):
        return _ARCHETYPES["anthropic/adaptive-sampling"]
    return _ARCHETYPES["anthropic/sampling"]


def _infer_gemini_archetype(raw_low: str) -> ContractArchetype:
    if _GEMINI_BUDGET_RE.search(raw_low):
        return _ARCHETYPES["google/gemini-budget"]
    return _ARCHETYPES["google/gemini-level"]


def infer_archetype(identifier: str, provider_type: str | None = None) -> ContractArchetype:
    """Map any raw model identifier (including future releases) to a contract archetype."""
    raw_low = identifier.lower()
    low = raw_low.replace(".", "-")

    if "claude" in low:
        return _infer_claude_archetype(low)
    if "gemini" in raw_low:
        return _infer_gemini_archetype(raw_low)
    if "grok" in low or provider_type == "xai":
        return _ARCHETYPES["xai/grok"]
    if _OPENAI_REASONING_RE.search(raw_low):
        return _ARCHETYPES["openai/reasoning"]
    if "gpt-" in low or provider_type == "openai":
        return _ARCHETYPES["openai/chat"]
    if provider_type in {"ollama", "lmstudio"}:
        return _ARCHETYPES["local/chat"]
    if _OPENWEIGHT_REASONING_RE.search(raw_low):
        return _ARCHETYPES["openweight/reasoning"]
    return _ARCHETYPES["generic/chat"]


def _coerce_reasoning_mode(raw: Any, default: ReasoningMode) -> ReasoningMode:
    if isinstance(raw, ReasoningMode):
        return raw
    if isinstance(raw, str):
        try:
            return ReasoningMode(raw)
        except ValueError:
            return default
    return default


def _coerce_positive_int(raw: Any, default: int | None) -> int | None:
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
        return raw
    return default


def _unsupported_from_supported_params(
    base_unsupported: list[str], supported_params: list[str] | None
) -> list[str]:
    if supported_params is None:
        return base_unsupported
    supported = set(supported_params)
    inferred = [p for p in _TRACKED_SAMPLERS if p not in supported]
    return list(dict.fromkeys([*base_unsupported, *inferred]))


def list_archetypes() -> list[ContractArchetype]:
    """Return all built-in wire-contract archetypes."""
    return list(_ARCHETYPES.values())


def resolve_capabilities(
    identifier: str,
    *,
    stored: dict[str, Any] | None = None,
    provider_type: str | None = None,
) -> CapabilityProfile:
    """Resolve effective capabilities: ``archetype < stored live metadata < overrides``."""
    data = stored or {}
    raw_overrides = data.get("overrides")
    overrides: dict[str, Any] = raw_overrides if isinstance(raw_overrides, dict) else {}

    archetype_override = overrides.get("archetype")
    if isinstance(archetype_override, str) and archetype_override in _ARCHETYPES:
        archetype = _ARCHETYPES[archetype_override]
    else:
        archetype = infer_archetype(identifier, provider_type)

    merged_meta: dict[str, Any] = {
        k: v for k, v in data.items() if k != "overrides" and v is not None
    }
    merged_meta.update({k: v for k, v in overrides.items() if v is not None})

    parameters = dict(archetype.parameters)
    supported_params = merged_meta.get("supported_parameters")
    if not isinstance(supported_params, list):
        supported_params = None

    raw_unsupported = merged_meta.get("unsupported_parameters")
    if isinstance(raw_unsupported, list):
        unsupported = [str(x) for x in raw_unsupported]
    else:
        unsupported = _unsupported_from_supported_params(
            list(archetype.unsupported_parameters), supported_params
        )

    tokenizer = merged_meta.get("tokenizer")
    if not isinstance(tokenizer, dict):
        tokenizer = None

    metadata_source = str(merged_meta.get("metadata_source") or "archetype")
    if overrides:
        metadata_source = (
            "override" if metadata_source == "archetype" else f"{metadata_source}+override"
        )

    return CapabilityProfile(
        archetype=archetype.archetype_id,
        name=archetype.name,
        vendor=_infer_vendor(identifier, archetype.vendor),
        parameters=parameters,
        unsupported_parameters=unsupported,
        reasoning_mode=_coerce_reasoning_mode(
            merged_meta.get("reasoning_mode"), archetype.reasoning_mode
        ),
        context_window=_coerce_positive_int(
            merged_meta.get("context_window"), archetype.default_context_window
        ),
        max_output_tokens=_coerce_positive_int(
            merged_meta.get("max_output_tokens"), archetype.default_max_output_tokens
        ),
        supports_vision=bool(merged_meta.get("supports_vision", archetype.supports_vision)),
        supports_function_calling=bool(
            merged_meta.get("supports_function_calling", archetype.supports_function_calling)
        ),
        supports_prompt_caching=bool(
            merged_meta.get("supports_prompt_caching", archetype.supports_prompt_caching)
        ),
        tokenizer=tokenizer,
        metadata_source=metadata_source,
        overrides=dict(overrides),
    )


def merge_discovered_capabilities(
    existing: dict[str, Any] | None,
    discovered: dict[str, Any],
) -> dict[str, Any]:
    """Update live-discovered capability fields while preserving user ``overrides``."""
    current = dict(existing or {})
    overrides = current.get("overrides")
    updated = {k: v for k, v in discovered.items() if v is not None}
    merged = {k: v for k, v in current.items() if k != "overrides"}
    merged.update(updated)
    if isinstance(overrides, dict) and overrides:
        merged["overrides"] = overrides
    return merged
