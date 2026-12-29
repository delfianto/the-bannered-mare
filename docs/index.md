---
layout: home
hero:
  name: The Bannered Mare
  text: Self-Hosted AI Roleplay
  tagline: Bring your own API keys or local models for characters, lorebooks, semantic memory, and streaming roleplay. Deploy with Docker or run standalone.
  actions:
    - theme: brand
      text: Deploy with Docker
      link: /guide/docker
    - theme: alt
      text: Using the App
      link: /guide/using-the-app
    - theme: alt
      text: Run Standalone
      link: /guide/standalone
    - theme: alt
      text: View on GitHub
      link: https://github.com/delfianto/the-bannered-mare
features:
  - icon: 🐳
    title: Deploy with Docker
    details: Recommended setup using Compose and ghcr.io/delfianto/postgres:19 (Linux primary; Windows & macOS notes included).
    link: /guide/docker
  - icon: 💻
    title: Run Standalone
    details: Run the FastAPI backend and Vue frontend directly with uv and Bun, or preview the UI in zero-setup mock mode.
    link: /guide/standalone
  - icon: 🔌
    title: Connect Providers & Models
    details: Live model discovery, automatic capability profiles, OpenRouter, Gemini, Anthropic, OpenAI, OpenCode, Ollama, and LM Studio.
    link: /guide/connecting-providers
  - icon: 🍺
    title: Using the App
    details: Setup wizard, character cards (V1/V2 PNG/JSON), swipes, branching, lorebooks, semantic memory, loadouts, and custom themes.
    link: /guide/using-the-app
  - icon: ⚙️
    title: Configuration & Help
    details: Environment variables, models.dev cache, optional RAG settings, backups, and fixes for common issues.
    link: /guide/configuration
  - icon: 🛠️
    title: Developer Docs
    details: Architecture deep-dives, REST API reference, provider wire-format specs, and the SillyTavern design study.
    link: /architecture/
---

<Figure tag="Preview" title="The Bannered Mare home screen (sample mock data)">

![The Bannered Mare home dashboard showing recent tales and sidebar navigation](/screenshots/home.webp)

<template #caption>

All screenshots in this guide are captured from the built-in MSW mock harness with sample data. Click any image to zoom.

</template>
</Figure>
