# LLM Providers

This section documents the provider APIs used by The Bannered Mare's multi-provider adapter
system. Each page covers one provider's endpoints, authentication, request and response schemas,
streaming format, parameter allowlists, and provider-specific features, serving as the contract
for its `ProviderAdapter` implementation. Read the
[Landscape & Gap Analysis](/providers/landscape) first for the cross-provider overview, then open
the page for a specific provider.

::: warning Accuracy & provenance
These pages were written as implementation guidelines and reflect each provider's API **as of its
creation date** below. Providers often add, deprecate, or change models, parameters, and behavior.
Check the official documentation before changing an implementation.
:::

## Cloud Providers

| Provider | Coverage | Created |
|----------|----------|---------|
| [OpenAI](/providers/openai) | Chat Completions API (GPT-4o, o1/o3, …) | 2026-04-06 |
| [Anthropic](/providers/anthropic) | Messages API (Claude 4.x family) | 2026-04-06 |
| [Google Gemini](/providers/gemini) | Gemini API (Gemini 2.x family) | 2026-04-06 |
| [xAI](/providers/xai) | Grok API (Grok 4.10 / 4.20 family) | 2026-04-07 |
| [OpenRouter](/providers/openrouter) | Unified API (multi-provider routing) | 2026-04-06 |

> **OpenCode Zen / OpenCode Go:** Both use OpenAI-compatible endpoints (`opencode` at
> `https://opencode.ai/zen/v1` and `opencode_go` at `https://opencode.ai/zen/go/v1`). OpenCode Go
> uses `OpenCodeGoAdapter` to send the required `x-opencode-session` header automatically. See
> [Connect Providers & Models](/guide/connecting-providers) for user setup.

## Local / Self-Hosted

| Provider | Coverage | Created |
|----------|----------|---------|
| [Ollama](/providers/ollama) | Native + OpenAI-compatible endpoints | 2026-04-06 |
| [Local Backends](/providers/local-backends) | LM Studio · llama.cpp · Oobabooga · vLLM · KoboldCpp · TabbyAPI | 2026-04-06 |

## Cross-Provider

| Page | Description | Created |
|------|-------------|---------|
| [Landscape & Gap Analysis](/providers/landscape) | Differences between providers and how the adapter layer handles them | 2026-04-06 |

## Official Documentation

| Provider | Documentation |
|----------|---------------|
| OpenAI | <https://platform.openai.com/docs/api-reference> |
| Anthropic | <https://docs.anthropic.com/en/api> |
| Google Gemini | <https://ai.google.dev/api> |
| xAI | <https://docs.x.ai/api> |
| OpenRouter | <https://openrouter.ai/docs> |
| Ollama | <https://github.com/ollama/ollama/blob/main/docs/api.md> |

---

*Reference for The Bannered Mare's `ProviderAdapter` system. Initial creation 2026-04-06; last
updated 2026-04-07.*
