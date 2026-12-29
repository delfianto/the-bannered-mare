"""Wiring tests for the Arli AI first-class provider."""

from unittest.mock import MagicMock, patch

import httpx
import pytest
from src.provider.models import PROVIDER_CONFIGS, Provider, ProviderType
from src.provider.text.adapters import get_adapter
from src.provider.text.adapters.arliai import ArliAIAdapter
from src.provider.text.adapters.openai import OpenAIAdapter
from src.provider.text.discovery import ArliAIDiscoveryClient, get_discovery_client
from src.provider.text.gateway import ProviderGateway


def _mock_response(json_data: object) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


class TestArliAIProviderConfig:
    def test_config_metadata(self) -> None:
        config = PROVIDER_CONFIGS[ProviderType.ARLIAI]
        assert config.display_name == "Arli AI"
        assert config.env_var_name == "ARLI_TXT_API_KEY"
        assert config.default_base_url == "https://api.arliai.com/v1"
        assert config.requires_api_key is True
        assert config.identifier_style == "bare name"

    def test_reads_fixed_env_var(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from src.core.persistence.enums import ProviderCapability

        monkeypatch.setenv("ARLI_TXT_API_KEY", "sk-arli")
        monkeypatch.setenv("ARLI_IMG_API_KEY", "sk-img")
        provider = Provider(
            name="Arli AI",
            provider_type=ProviderType.ARLIAI,
            capabilities=[ProviderCapability.TEXT.value, ProviderCapability.IMAGE.value],
        )
        assert provider.get_env_var_name() == "ARLI_TXT_API_KEY"
        assert provider.get_api_key() == "sk-arli"
        assert provider.has_api_key() is True
        assert provider.has_capability(ProviderCapability.IMAGE) is True
        assert provider.get_env_var_name_for(ProviderCapability.IMAGE) == "ARLI_IMG_API_KEY"
        assert provider.get_api_key_for(ProviderCapability.IMAGE) == "sk-img"
        assert provider.image_env_var_name == "ARLI_IMG_API_KEY"
        assert provider.image_api_key_configured is True

        # Empty env var (e.g. `KEY=` in .env) must report unconfigured.
        monkeypatch.setenv("ARLI_IMG_API_KEY", "   ")
        assert provider.get_api_key_for(ProviderCapability.IMAGE) is None
        assert provider.image_api_key_configured is False


class TestArliAIAdapter:
    def test_registered_adapter(self) -> None:
        adapter = get_adapter(ProviderType.ARLIAI)
        assert isinstance(adapter, OpenAIAdapter)
        assert isinstance(adapter, ArliAIAdapter)

    def test_build_url_handles_with_and_without_v1(self) -> None:
        adapter = ArliAIAdapter()
        assert (
            adapter.build_url("https://api.arliai.com/v1", "Gemma-4-31B-Derestricted", False)
            == "https://api.arliai.com/v1/chat/completions"
        )
        assert (
            adapter.build_url("https://api.arliai.com", "Gemma-4-31B-Derestricted", True)
            == "https://api.arliai.com/v1/chat/completions"
        )

    def test_build_payload_keeps_vllm_samplers_and_drops_top_a(self) -> None:
        adapter = ArliAIAdapter()
        payload = adapter.build_payload(
            messages=[{"role": "user", "content": "hi"}],
            model="Gemma-4-31B-Derestricted",
            stream=True,
            parameters={
                "temperature": 0.9,
                "min_p": 0.05,
                "top_k": 40,
                "top_a": 0.2,
                "repetition_penalty": 1.08,
            },
        )
        assert payload["temperature"] == 0.9
        assert payload["min_p"] == 0.05
        assert payload["top_k"] == 40
        assert payload["repetition_penalty"] == 1.08
        assert "top_a" not in payload
        assert payload["stream_options"] == {"include_usage": True}

    def test_minimize_reasoning_sets_none_and_hide_thinking(self) -> None:
        adapter = ArliAIAdapter()
        payload = adapter.build_payload(
            messages=[{"role": "user", "content": "summarize"}],
            model="Qwen3.8-27B-Serenity",
            stream=False,
            parameters={"reasoning_effort": "high", "thinking": {"type": "enabled"}},
            minimize_reasoning=True,
        )
        assert payload["reasoning_effort"] == "none"
        assert payload["hide_thinking"] is True
        assert "reasoning" not in payload

    def test_gateway_prepares_bearer_auth(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ARLI_TXT_API_KEY", "sk-arli")
        provider = Provider(name="Arli AI", provider_type=ProviderType.ARLIAI)
        model = MagicMock()
        model.parameters = {}
        model.resolved_capabilities = MagicMock()
        model.resolved_capabilities.parameters = {}
        model.resolved_capabilities.unsupported_parameters = []
        model.resolved_capabilities.reasoning_mode = None
        gw = ProviderGateway(provider, model, "Gemma-4-31B-Derestricted")
        url, headers, payload, _ = gw._prepare_request(
            [{"role": "user", "content": "hi"}], stream=False
        )
        assert url == "https://api.arliai.com/v1/chat/completions"
        assert headers["Authorization"] == "Bearer sk-arli"
        assert payload["model"] == "Gemma-4-31B-Derestricted"


class TestArliAIDiscoveryClient:
    def test_registered_discovery_client(self) -> None:
        assert isinstance(get_discovery_client(ProviderType.ARLIAI), ArliAIDiscoveryClient)

    def test_merges_key_scoped_models_with_public_catalog_metadata(self) -> None:
        v1_resp = _mock_response(
            {
                "data": [
                    {"id": "Gemma-4-31B-Derestricted"},
                    {"id": "Custom-Unlisted-Model"},
                ]
            }
        )
        all_resp = _mock_response(
            [
                {
                    "name": "Gemma-4-31B-Derestricted",
                    "status": True,
                    "reasoning": True,
                    "vlm": True,
                    "contextSize": "262144",
                    "quant": "r128 on FP8",
                },
                {
                    "name": "Blocked-By-Key-Filter",
                    "status": False,
                    "reasoning": False,
                    "vlm": False,
                    "contextSize": "131072",
                },
            ]
        )

        with patch("src.provider.text.discovery.httpx.Client") as mock_client_cls:
            mock_get = mock_client_cls.return_value.__enter__.return_value.get
            mock_get.side_effect = [v1_resp, all_resp]
            models = ArliAIDiscoveryClient().list_models("https://api.arliai.com/v1", "sk-arli")

        # Auth header sent to /v1/models only; public /model/all gets no key.
        assert mock_get.call_args_list[0].args == ("https://api.arliai.com/v1/models",)
        assert mock_get.call_args_list[0].kwargs == {"headers": {"Authorization": "Bearer sk-arli"}}
        assert mock_get.call_args_list[1].args == ("https://api.arliai.com/model/all",)
        assert mock_get.call_args_list[1].kwargs == {}

        assert [m.identifier for m in models] == [
            "Gemma-4-31B-Derestricted",
            "Custom-Unlisted-Model",
        ]
        enriched = models[0]
        assert enriched.display_name == "Gemma-4-31B-Derestricted"
        assert enriched.state == "loaded"
        assert enriched.max_context_length == 262144
        assert enriched.quantization == "r128 on FP8"
        assert enriched.supports_vision is True
        assert enriched.supports_reasoning is True
        assert enriched.metadata_source == "arliai"

        plain = models[1]
        assert plain.display_name == "Custom-Unlisted-Model"
        assert plain.metadata_source is None

    def test_falls_back_when_model_all_fails(self) -> None:
        v1_resp = _mock_response({"data": [{"id": "Gemma-4-31B-Serenity-v1.1"}]})
        with patch("src.provider.text.discovery.httpx.Client") as mock_client_cls:
            mock_get = mock_client_cls.return_value.__enter__.return_value.get
            mock_get.side_effect = [v1_resp, httpx.ConnectError("catalog unavailable")]
            models = ArliAIDiscoveryClient().list_models("https://api.arliai.com/v1", "sk-arli")

        assert len(models) == 1
        assert models[0].identifier == "Gemma-4-31B-Serenity-v1.1"
        assert models[0].state == "loaded"
        assert models[0].metadata_source is None

    def test_offline_status_maps_to_not_loaded(self) -> None:
        v1_resp = _mock_response({"data": [{"id": "Gemma-4-31B-Offline"}]})
        all_resp = _mock_response(
            [
                {
                    "name": "Gemma-4-31B-Offline",
                    "status": False,
                    "reasoning": True,
                    "vlm": False,
                    "contextSize": 202752,
                }
            ]
        )
        with patch("src.provider.text.discovery.httpx.Client") as mock_client_cls:
            mock_get = mock_client_cls.return_value.__enter__.return_value.get
            mock_get.side_effect = [v1_resp, all_resp]
            models = ArliAIDiscoveryClient().list_models("https://api.arliai.com/v1", "sk-arli")

        assert models[0].state == "not-loaded"
        assert models[0].max_context_length == 202752
        assert models[0].supports_vision is False
        assert models[0].supports_reasoning is True
