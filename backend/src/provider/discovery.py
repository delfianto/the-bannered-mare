"""Live model discovery + load/unload for local providers (Ollama, LM Studio).

Sync `httpx.Client` throughout — matches this module's existing sync-only
style (routes stay `def`, FastAPI runs them in its threadpool), consistent
with `ProviderService`/`ProviderRepository` being sync everywhere except
chat messages.
"""

import re
from typing import Protocol

import httpx

from src.core.logging import get_logger
from src.core.persistence.enums import ProviderType
from src.provider.adapters.lmstudio import strip_v1_suffix
from src.provider.schemas import DiscoveredModel

logger = get_logger(__name__)

_LIST_TIMEOUT = 10.0
_LOAD_TIMEOUT = 120.0

# Anthropic's /models lists the dated snapshot (claude-haiku-4-5-20251001), but
# the undated alias (claude-haiku-4-5) is equally callable and is what we store —
# so strip the trailing -YYYYMMDD to keep route identifiers consistent.
_ANTHROPIC_DATE_RE = re.compile(r"-\d{8}$")


class ModelDiscoveryClient(Protocol):
    """Queries a local provider's native API for its model inventory."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        """Return every model installed on the server, with load state."""
        ...

    def load_model(self, base_url: str, identifier: str) -> None:
        """Load a model into memory."""
        ...

    def unload_model(self, base_url: str, identifier: str) -> None:
        """Unload a model from memory."""
        ...

    def delete_model(self, base_url: str, identifier: str) -> None:
        """Delete/remove a model from the server."""
        ...


class OllamaDiscoveryClient:
    """Ollama's native API: /api/tags (installed), /api/ps (loaded)."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = base_url.rstrip("/")
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            tags_resp = client.get(f"{clean_url}/api/tags")
            tags_resp.raise_for_status()
            ps_resp = client.get(f"{clean_url}/api/ps")
            ps_resp.raise_for_status()
        loaded_names = {m["model"] for m in ps_resp.json().get("models", [])}

        models: list[DiscoveredModel] = []
        for m in tags_resp.json().get("models", []):
            details = m.get("details") or {}
            models.append(
                DiscoveredModel(
                    identifier=m["model"],
                    display_name=m.get("name", m["model"]),
                    state="loaded" if m["model"] in loaded_names else "not-loaded",
                    size_bytes=m.get("size"),
                    quantization=details.get("quantization_level"),
                    max_context_length=None,  # requires a per-model /api/show call
                )
            )
        return models

    def load_model(self, base_url: str, identifier: str) -> None:
        self._generate(base_url, identifier, keep_alive=-1)

    def unload_model(self, base_url: str, identifier: str) -> None:
        self._generate(base_url, identifier, keep_alive=0)

    def delete_model(self, base_url: str, identifier: str) -> None:
        clean_url = base_url.rstrip("/")
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.request(
                "DELETE",
                f"{clean_url}/api/delete",
                json={"name": identifier},
            )
            resp.raise_for_status()

    def _generate(self, base_url: str, identifier: str, keep_alive: int) -> None:
        clean_url = base_url.rstrip("/")
        with httpx.Client(timeout=_LOAD_TIMEOUT) as client:
            resp = client.post(
                f"{clean_url}/api/generate",
                json={"model": identifier, "prompt": "", "keep_alive": keep_alive},
            )
            resp.raise_for_status()


class LMStudioDiscoveryClient:
    """LM Studio's native v1 REST API (0.4.0+): /api/v1/models[/load|/unload]."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = strip_v1_suffix(base_url)
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{clean_url}/api/v1/models")
            resp.raise_for_status()

        models: list[DiscoveredModel] = []
        for m in resp.json().get("models", []):
            quantization = m.get("quantization") or {}
            models.append(
                DiscoveredModel(
                    identifier=m["key"],
                    display_name=m.get("display_name", m["key"]),
                    state="loaded" if m.get("loaded_instances") else "not-loaded",
                    size_bytes=m.get("size_bytes"),
                    quantization=quantization.get("name"),
                    max_context_length=m.get("max_context_length"),
                )
            )
        return models

    def load_model(self, base_url: str, identifier: str) -> None:
        clean_url = strip_v1_suffix(base_url)
        with httpx.Client(timeout=_LOAD_TIMEOUT) as client:
            resp = client.post(f"{clean_url}/api/v1/models/load", json={"model": identifier})
            resp.raise_for_status()

    def unload_model(self, base_url: str, identifier: str) -> None:
        clean_url = strip_v1_suffix(base_url)
        with httpx.Client(timeout=_LOAD_TIMEOUT) as client:
            resp = client.post(
                f"{clean_url}/api/v1/models/unload", json={"instance_id": identifier}
            )
            resp.raise_for_status()

    def delete_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("LM Studio does not support model deletion via API")


# Canonical display casing for tokens that title()/capitalize() would mangle —
# acronyms (GPT, GLM) and CamelCase brand names (DeepSeek, MiniMax, MiMo).
_NAME_CASING = {
    "gpt": "GPT",
    "glm": "GLM",
    "deepseek": "DeepSeek",
    "minimax": "MiniMax",
    "mimo": "MiMo",
    "qwen": "Qwen",
    "tts": "TTS",
    "hd": "HD",
    "ai": "AI",
    "llm": "LLM",
}


# Longest-first so a fused brand splits on its longest known prefix.
_CASING_PREFIXES = sorted(_NAME_CASING, key=len, reverse=True)


def _humanize_token(tok: str) -> list[str]:
    """Normalize one dash/underscore-separated token into display word(s)."""
    low = tok.lower()
    if low in _NAME_CASING:
        return [_NAME_CASING[low]]
    # Brand/acronym fused to a version tag, e.g. ``qwen3.7`` -> ``Qwen`` + ``3.7``.
    # The digit guard prevents false splits like ``airoboros`` (ai + roboros).
    fused = next(
        (p for p in _CASING_PREFIXES if low.startswith(p) and low[len(p) : len(p) + 1].isdigit()),
        None,
    )
    if fused:
        return [_NAME_CASING[fused], tok[len(fused) :]]
    if tok[:1].isalpha():
        # Pure words lowercase the tail ("mini" -> "Mini"); version tokens keep
        # theirs ("m3" -> "M3", "hy3" -> "Hy3", "v2.5" -> "V2.5").
        return [tok.capitalize() if tok.isalpha() else tok[:1].upper() + tok[1:]]
    return [tok]


def _humanize_model_id(model_id: str) -> str:
    """Best-effort friendly name for providers that only return raw ids (OpenAI).

    e.g. ``gpt-4o-mini`` -> ``GPT 4o Mini``. Number-led version tokens (``4o``,
    ``3.5``) are left as-is; letter-led ones get a leading capital (``m3`` ->
    ``M3``, ``hy3`` -> ``Hy3``). A brand fused to its version (``qwen3.7`` ->
    ``Qwen 3.7``) is split; a leading vendor prefix (``vendor/model``) is dropped.
    """
    tail = model_id.rsplit("/", 1)[-1]
    words = [w for tok in tail.replace("_", "-").split("-") for w in _humanize_token(tok) if w]
    return " ".join(words)


class OpenAIDiscoveryClient:
    """OpenAI compatible model listing."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = base_url.rstrip("/")
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{clean_url}/models", headers=headers)
            resp.raise_for_status()

        models: list[DiscoveredModel] = []
        for m in resp.json().get("data", []):
            model_id = m.get("id")
            if not model_id:
                continue
            # OpenRouter (and some OpenAI-compatible gateways) return a friendly
            # `name`; OpenAI's /v1/models returns only ids, so humanize those.
            friendly = m.get("name")
            models.append(
                DiscoveredModel(
                    identifier=model_id,
                    display_name=friendly or _humanize_model_id(model_id),
                    state="loaded",
                    size_bytes=None,
                    quantization=None,
                    max_context_length=None,
                )
            )
        return models

    def load_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support loading models")

    def unload_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support unloading models")

    def delete_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support deleting models")


def _parse_openrouter_model(raw: dict[str, object]) -> DiscoveredModel | None:
    model_id = raw.get("id")
    if not isinstance(model_id, str) or not model_id:
        return None
    top_provider = raw.get("top_provider")
    top = top_provider if isinstance(top_provider, dict) else {}
    architecture = raw.get("architecture")
    arch = architecture if isinstance(architecture, dict) else {}
    raw_params = raw.get("supported_parameters")
    supported_params = (
        [p for p in raw_params if isinstance(p, str)] if isinstance(raw_params, list) else None
    )
    modalities = arch.get("input_modalities")
    ctx = raw.get("context_length")
    max_out = top.get("max_completion_tokens")
    name = raw.get("name")
    return DiscoveredModel(
        identifier=model_id,
        display_name=name if isinstance(name, str) and name else _humanize_model_id(model_id),
        state="loaded",
        max_context_length=ctx if isinstance(ctx, int) and ctx > 0 else None,
        max_output_tokens=max_out if isinstance(max_out, int) and max_out > 0 else None,
        supported_parameters=supported_params,
        supports_vision=("image" in modalities) if isinstance(modalities, list) else None,
        supports_reasoning=("reasoning" in supported_params)
        if supported_params is not None
        else None,
        supports_tools=("tools" in supported_params) if supported_params is not None else None,
        metadata_source="openrouter",
    )


class OpenRouterDiscoveryClient(OpenAIDiscoveryClient):
    """OpenRouter listing preserving context, output limits, params, and modalities."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = base_url.rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{clean_url}/models", headers=headers)
            resp.raise_for_status()

        parsed = (_parse_openrouter_model(m) for m in resp.json().get("data", []))
        return [m for m in parsed if m is not None]


class OpenCodeDiscoveryClient(OpenAIDiscoveryClient):
    """OpenCode Zen/Go listing.

    OpenCode is OpenAI-compatible but its ``/models`` returns poorly-cased
    display names (e.g. ``Minimax m3``, ``Glm 5.2``, ``qwen3.7 max``). The raw
    ids are clean, so derive the display name from the id via the shared
    humanizer rather than trusting the provider's ``name``.
    """

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        return [
            m.model_copy(update={"display_name": _humanize_model_id(m.identifier)})
            for m in super().list_models(base_url, api_key)
        ]


def _parse_arliai_context_size(raw: object) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, str) and raw.strip().isdigit():
        value = int(raw.strip())
        return value if value > 0 else None
    return None


def _parse_arliai_model(
    raw: dict[str, object],
    meta: dict[str, object] | None,
) -> DiscoveredModel | None:
    model_id = raw.get("id")
    if not isinstance(model_id, str) or not model_id:
        return None
    raw_name = raw.get("name")
    fallback_name = raw_name if isinstance(raw_name, str) and raw_name else model_id
    if not meta:
        return DiscoveredModel(
            identifier=model_id,
            display_name=fallback_name,
            state="loaded",
        )
    meta_name = meta.get("name")
    quant = meta.get("quant")
    vlm = meta.get("vlm")
    reasoning = meta.get("reasoning")
    status = meta.get("status")
    return DiscoveredModel(
        identifier=model_id,
        display_name=meta_name if isinstance(meta_name, str) and meta_name else fallback_name,
        state="not-loaded" if status is False else "loaded",
        quantization=quant if isinstance(quant, str) and quant else None,
        max_context_length=_parse_arliai_context_size(meta.get("contextSize")),
        supports_vision=vlm if isinstance(vlm, bool) else None,
        supports_reasoning=reasoning if isinstance(reasoning, bool) else None,
        metadata_source="arliai",
    )


class ArliAIDiscoveryClient(OpenAIDiscoveryClient):
    """Arli AI listing: ``/v1/models`` (key-scoped) enriched from public ``/model/all``."""

    def _fetch_catalog_metadata(
        self, client: httpx.Client, root_url: str
    ) -> dict[str, dict[str, object]]:
        try:
            resp = client.get(f"{root_url}/model/all")
            resp.raise_for_status()
            payload = resp.json()
        except httpx.HTTPError, ValueError:
            # Best-effort enrichment: keep the key-scoped /v1/models list working
            # if /model/all is unreachable or a custom proxy omits it.
            logger.debug("arliai_model_all_skipped", exc_info=True)
            return {}
        if not isinstance(payload, list):
            return {}
        return {
            item["name"]: item
            for item in payload
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        root_url = strip_v1_suffix(base_url)
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{root_url}/v1/models", headers=headers)
            resp.raise_for_status()
            raw_models = resp.json().get("data", [])
            meta_by_name = self._fetch_catalog_metadata(client, root_url)

        parsed = (
            _parse_arliai_model(m, meta_by_name.get(str(m.get("id", ""))))
            for m in raw_models
            if isinstance(m, dict)
        )
        return [m for m in parsed if m is not None]


class AnthropicDiscoveryClient:
    """Anthropic model listing."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = base_url.rstrip("/")
        headers = {
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["x-api-key"] = api_key

        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{clean_url}/models", headers=headers)
            resp.raise_for_status()

        models: list[DiscoveredModel] = []
        seen: set[str] = set()
        for m in resp.json().get("data", []):
            model_id = m.get("id")
            if not model_id:
                continue
            identifier = _ANTHROPIC_DATE_RE.sub("", model_id)
            # Two dated snapshots of one model collapse to the same alias — keep one.
            if identifier in seen:
                continue
            seen.add(identifier)
            models.append(
                DiscoveredModel(
                    identifier=identifier,
                    display_name=m.get("display_name", identifier),
                    state="loaded",
                    size_bytes=None,
                    quantization=None,
                    max_context_length=None,
                )
            )
        return models

    def load_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support loading models")

    def unload_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support unloading models")

    def delete_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support deleting models")


class GoogleDiscoveryClient:
    """Google Gemini model listing."""

    def list_models(self, base_url: str, api_key: str | None = None) -> list[DiscoveredModel]:
        clean_url = base_url.rstrip("/")
        params = {}
        if api_key:
            params["key"] = api_key

        with httpx.Client(timeout=_LIST_TIMEOUT) as client:
            resp = client.get(f"{clean_url}/v1beta/models", params=params)
            resp.raise_for_status()

        models: list[DiscoveredModel] = []
        for m in resp.json().get("models", []):
            name = m.get("name", "")
            if not name:
                continue
            # The v1beta list returns fully-qualified names (`models/gemini-2.5-pro`),
            # but the callable id — and what we seed/store as a route — is the bare
            # tail. Strip the prefix so discovery lines up with the registry.
            identifier = name.removeprefix("models/")
            models.append(
                DiscoveredModel(
                    identifier=identifier,
                    display_name=m.get("displayName") or identifier,
                    state="loaded",
                    size_bytes=None,
                    quantization=None,
                    max_context_length=m.get("inputTokenLimit"),
                )
            )
        return models

    def load_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support loading models")

    def unload_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support unloading models")

    def delete_model(self, base_url: str, identifier: str) -> None:
        raise NotImplementedError("Cloud providers do not support deleting models")


_REGISTRY: dict[ProviderType, ModelDiscoveryClient] = {
    ProviderType.OLLAMA: OllamaDiscoveryClient(),
    ProviderType.LMSTUDIO: LMStudioDiscoveryClient(),
    ProviderType.OPENAI: OpenAIDiscoveryClient(),
    ProviderType.ANTHROPIC: AnthropicDiscoveryClient(),
    ProviderType.GOOGLE: GoogleDiscoveryClient(),
    ProviderType.OPENROUTER: OpenRouterDiscoveryClient(),
    ProviderType.XAI: OpenAIDiscoveryClient(),
    ProviderType.OPENCODE: OpenCodeDiscoveryClient(),
    ProviderType.OPENCODE_GO: OpenCodeDiscoveryClient(),
    ProviderType.ARLIAI: ArliAIDiscoveryClient(),
    ProviderType.CUSTOM: OpenAIDiscoveryClient(),
}


def get_discovery_client(provider_type: ProviderType) -> ModelDiscoveryClient | None:
    """Look up the discovery client for a provider type, if it supports one."""
    return _REGISTRY.get(provider_type)
