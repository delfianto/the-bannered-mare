"""Unit tests for zero-seeding contract archetypes and capability resolution."""

from src.core.persistence.enums import ReasoningMode
from src.model.capabilities import (
    infer_archetype,
    list_archetypes,
    merge_discovered_capabilities,
    resolve_capabilities,
)


def test_archetype_inference_covers_current_and_future_releases() -> None:
    assert infer_archetype("claude-opus-4-8").archetype_id == "anthropic/adaptive-no-sampling"
    assert infer_archetype("claude-opus-5-2").archetype_id == "anthropic/adaptive-no-sampling"
    assert (
        infer_archetype("anthropic/claude-sonnet-4.6").archetype_id == "anthropic/adaptive-sampling"
    )
    assert infer_archetype("claude-haiku-4-5").archetype_id == "anthropic/sampling"
    assert infer_archetype("gemini-2.5-pro").archetype_id == "google/gemini-budget"
    assert infer_archetype("gemini-4.2-flash").archetype_id == "google/gemini-level"
    assert infer_archetype("gpt-5.6").archetype_id == "openai/reasoning"
    assert infer_archetype("o4-mini").archetype_id == "openai/reasoning"
    assert infer_archetype("gpt-4o-mini").archetype_id == "openai/chat"
    assert infer_archetype("grok-4.5", "xai").archetype_id == "xai/grok"
    assert infer_archetype("llama3.1:8b", "ollama").archetype_id == "local/chat"
    assert infer_archetype("deepseek/deepseek-v5").archetype_id == "openweight/reasoning"
    assert infer_archetype("unknown/custom-model").archetype_id == "generic/chat"
    assert len(list_archetypes()) >= 10


def test_resolve_capabilities_precedence_and_supported_params() -> None:
    profile = resolve_capabilities(
        "vendor/new-model",
        stored={
            "context_window": 256_000,
            "max_output_tokens": 16_384,
            "supported_parameters": ["temperature", "top_p"],
            "supports_vision": True,
            "reasoning_mode": "optional",
            "metadata_source": "openrouter",
            "overrides": {
                "context_window": 100_000,
                "reasoning_mode": "none",
            },
        },
    )
    assert profile.context_window == 100_000
    assert profile.max_output_tokens == 16_384
    assert profile.supports_vision is True
    assert profile.reasoning_mode == ReasoningMode.NONE
    assert "top_k" in profile.unsupported_parameters
    assert "temperature" not in profile.unsupported_parameters
    assert profile.metadata_source == "openrouter+override"


def test_merge_discovered_capabilities_preserves_overrides() -> None:
    existing = {
        "context_window": 128_000,
        "overrides": {"context_window": 64_000, "tokenizer": {"kind": "heuristic"}},
    }
    merged = merge_discovered_capabilities(
        existing,
        {"context_window": 200_000, "supports_vision": True, "max_output_tokens": None},
    )
    assert merged["context_window"] == 200_000
    assert merged["supports_vision"] is True
    assert "max_output_tokens" not in merged
    assert merged["overrides"] == {"context_window": 64_000, "tokenizer": {"kind": "heuristic"}}
