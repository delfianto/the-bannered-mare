"""Live provider tests for loadout tuning parameters (opt-in integration suite)."""

import os

import pytest
from src.core.persistence.enums import ProviderType
from src.model.capabilities import resolve_capabilities
from src.provider.adapters import CompletionResponse
from src.provider.gateway import ProviderGateway

from tests.integration.conftest import (
    _make_model,
    _make_provider,
    has_anthropic_key,
    has_google_key,
    has_openai_key,
    has_openrouter_key,
)

pytestmark = pytest.mark.integration

PROMPT = [{"role": "user", "content": "Reply with exactly one word: pong"}]


def _assert_output(resp: CompletionResponse) -> None:
    assert isinstance(resp, CompletionResponse)
    assert resp.content.strip() or (resp.reasoning or "").strip(), "no content or reasoning"


@has_openai_key
@pytest.mark.asyncio
async def test_openai_tuned_params_accepted() -> None:
    model_id = os.environ.get("TBM_LIVE_OPENAI_MODEL", "gpt-4o-mini")
    profile = resolve_capabilities(model_id, provider_type="openai")
    provider = _make_provider(
        ProviderType.OPENAI, "https://api.openai.com/v1", os.environ["OPENAI_API_KEY"]
    )
    model = _make_model(
        model_id,
        family_params=profile.parameters,
        unsupported_params=profile.unsupported_parameters,
    )
    preset = {
        "temperature": 0.7,
        "top_p": 0.9,
        "frequency_penalty": 0.2,
        "presence_penalty": 0.1,
        "max_completion_tokens": 16,
        "seed": 42,
    }
    gw = ProviderGateway(provider, model, model.model_identifier, preset_parameters=preset)
    _assert_output(await gw.chat_completion(PROMPT))


@has_openai_key
@pytest.mark.asyncio
async def test_openai_unsupported_param_stripped() -> None:
    model_id = os.environ.get("TBM_LIVE_OPENAI_MODEL", "gpt-4o-mini")
    profile = resolve_capabilities(
        model_id,
        stored={"unsupported_parameters": ["reasoning_effort"]},
        provider_type="openai",
    )
    provider = _make_provider(
        ProviderType.OPENAI, "https://api.openai.com/v1", os.environ["OPENAI_API_KEY"]
    )
    model = _make_model(
        model_id,
        family_params=profile.parameters,
        unsupported_params=profile.unsupported_parameters,
    )
    preset = {"temperature": 0.5, "max_completion_tokens": 16, "reasoning_effort": "high"}
    gw = ProviderGateway(provider, model, model.model_identifier, preset_parameters=preset)
    _assert_output(await gw.chat_completion(PROMPT))


@has_anthropic_key
@pytest.mark.asyncio
async def test_anthropic_tuned_params_accepted() -> None:
    model_id = os.environ.get("TBM_LIVE_ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
    profile = resolve_capabilities(model_id, provider_type="anthropic")
    provider = _make_provider(
        ProviderType.ANTHROPIC, "https://api.anthropic.com/v1", os.environ["ANTHROPIC_API_KEY"]
    )
    model = _make_model(
        model_id,
        family_params=profile.parameters,
        unsupported_params=profile.unsupported_parameters,
    )
    preset = {"temperature": 0.7, "top_p": 0.9, "top_k": 40, "max_tokens": 16}
    gw = ProviderGateway(provider, model, model.model_identifier, preset_parameters=preset)
    _assert_output(await gw.chat_completion(PROMPT))


@has_google_key
@pytest.mark.asyncio
async def test_google_tuned_params_accepted() -> None:
    model_id = os.environ.get("TBM_LIVE_GOOGLE_MODEL", "gemini-2.5-flash")
    profile = resolve_capabilities(model_id, provider_type="google")
    provider = _make_provider(
        ProviderType.GOOGLE,
        "https://generativelanguage.googleapis.com",
        os.environ["GOOGLE_API_KEY"],
    )
    model = _make_model(
        model_id,
        family_params=profile.parameters,
        unsupported_params=profile.unsupported_parameters,
    )
    preset = {
        "temperature": 0.7,
        "top_p": 0.9,
        "top_k": 40,
        "max_output_tokens": 16,
        "thinking_budget": 0,
    }
    gw = ProviderGateway(provider, model, model.model_identifier, preset_parameters=preset)
    _assert_output(await gw.chat_completion(PROMPT))


@has_openrouter_key
@pytest.mark.asyncio
async def test_openrouter_extra_samplers_accepted() -> None:
    provider = _make_provider(
        ProviderType.OPENROUTER,
        "https://openrouter.ai/api/v1",
        os.environ["OPENROUTER_API_KEY"],
    )
    model = _make_model(
        os.environ.get("TBM_LIVE_OPENROUTER_MODEL", "nvidia/nemotron-3-nano-30b-a3b:free"),
        family_params={},
        model_params={"max_tokens": 256},
    )
    preset = {
        "temperature": 0.7,
        "top_p": 0.9,
        "top_k": 40,
        "min_p": 0.05,
        "top_a": 0.1,
        "repetition_penalty": 1.1,
    }
    gw = ProviderGateway(provider, model, model.model_identifier, preset_parameters=preset)
    _assert_output(await gw.chat_completion(PROMPT))
