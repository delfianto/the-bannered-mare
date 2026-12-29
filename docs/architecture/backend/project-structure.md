# Project Structure

The backend is a **modular monolith** organized into **vertical slices**. Instead of
grouping files by technical layer (all routers together, all models together), code is
grouped by **domain**: characters, chat sessions, providers, prompts, and so on. Each
domain keeps its router, service, repository, and schemas in one directory. Keeping related
code together makes navigation straightforward and limits coupling between slices.

## 1. Directory Structure Atlas

The codebase is organized as follows:

```text
backend/
├── alembic/                  # Database schema migrations (Alembic auto-managed)
├── src/                      # Source directory
│   ├── core/                 # Shared Kernel (Cross-cutting infrastructure)
│   │   ├── config.py         # Application configuration & environment variable loading
│   │   ├── exceptions.py     # Domain exception hierarchy (translated to HTTP by main.py's global handler)
│   │   ├── schemas.py        # Shared Pydantic base schemas
│   │   ├── logging/          # Structured logging + request-logging middleware
│   │   ├── persistence/      # Engines, sessions, base repositories, centralized models
│   │   └── utils/            # OpenAPI, reasoning, storage, upload, validators
│   ├── [domain_module]/      # Vertical Slices (Domain slices)
│   │   ├── router.py         # API interface layer (routing, payload validation)
│   │   ├── service.py        # Business logic layer (orchestrating repo tasks)
│   │   ├── repository.py     # Data access layer (SQLAlchemy 2.0 queries)
│   │   ├── repository_async.py  # Async data access (only where async is needed)
│   │   ├── models.py         # Pass-through re-export of the centralized ORM model
│   │   ├── schemas.py        # Pydantic schemas (DTOs for requests and responses)
│   │   └── dependencies.py   # FastAPI dependencies (database session & service providers)
│   ├── fixtures/             # Startup bootstrap data (providers, default templates)
│   ├── demo/                 # Minimal HTML chat UI served at /demo for manual testing
│   └── main.py               # Application entrypoint
├── tests/                    # Test suite mirroring the src/ structure
├── pyproject.toml            # Package, linter, and type-checker configs
└── alembic.ini               # Alembic configuration
```

The current domain slices are **admin**, **audit**, **bookmarks**, **character**,
**chat_message**, **chat_session**, **health**, **lore**, **model**,
**persona**, **preset**, **profile**, **prompt_fragment**, **prompt_template**,
**provider**, **rag**, and **st_import** (SillyTavern import). Each slice includes only the
files it needs:

- **Router-only slices:** `admin` (queries persisted audit logs through the `audit`
  slice's service) and `bookmarks` (thin read endpoints over existing models).
- **No-router slices:** `audit` has no router of its own (its data is served by `admin`)
  and contains a writer, an async repository, a service, and schemas.
- **Import-only slice:** `st_import` contains a parser, mapper, service, schemas, and errors
  without its own ORM model; it maps SillyTavern data into the `character` slice.

Three things sit outside the domain slices: the **shared kernel** (`src/core/`), which
holds infrastructure every slice depends on; the **fixtures** package, which seeds default
data at startup; and `main.py`, which wires the application together. The rest of the tree
is slices.

## 2. Shared Kernel (`src/core/`)

Cross-cutting infrastructure is grouped into `src/core/` so domain slices never repeat
boilerplate:

### Configuration (`config.py`)

Centralized environment and project settings powered by `pydantic-settings`. It loads and
validates configuration parameters like database URLs, log levels, allowed CORS origins,
token limits, and local asset storage paths.

### Exceptions (`exceptions.py`)

Defines the full domain exception hierarchy rooted at `BanneredMareException`. Alongside the
provider-facing errors (`ProviderException` and its specializations `ProviderAuthError`,
`ProviderTimeoutError`, `ProviderRateLimitError`, `ProviderInvalidRequestError`) it defines
the general domain exceptions `BadRequestError`, `NotFoundError`, `ConflictError`,
`ValidationError`, and `PayloadTooLargeError`. Each declares a `status_code`. Services and routers raise these domain exceptions instead
of FastAPI `HTTPException` (no code in `src/` raises `HTTPException`). A single global
handler in `main.py` (`_domain_exception_handler`) translates any `BanneredMareException`
to the matching HTTP status (404, 409, 422, 413, 502, …). Routers still rely on FastAPI's
built-in Pydantic validation for request-payload shape.

### Persistence Foundation (`persistence/`)

Initializes the SQLAlchemy synchronous and asynchronous engines and manages request-scoped
database sessions. Contains the `BaseRepository` and `AsyncBaseRepository` classes that
implement common CRUD logic, the centralized ORM models under `models/`, shared enums, and
persistence utilities (nanoid generation). This layer is detailed in
[Persistence Layer](/architecture/backend/persistence).

### Utilities (`utils/`)

Shared helper modules include `storage` (avatar and asset file handling with Pillow),
`upload` (reading size-capped uploads into a transport-agnostic `UploadedFile`), `reasoning`
(extracting `<think>`-style reasoning from model output), `validators` (identifier
validation), and `openapi` (generating the API schema). Jinja2 prompt and greeting
rendering is in a top-level `src/templating/` package because its render context depends on
domain models. Token counting is in `src/core/tokenization/`, which provides a
multi-backend tokenizer registry.

## 3. The Vertical-Slice Pattern

Each domain module (for example `character`, `chat_session`, `provider`) is separated into
single-responsibility layers. A request follows the same path down through these layers,
and only the service layer calls external providers:

<Figure tag="Figure 1" title="How a request travels through one slice" id="fig-slice-flow">
<svg viewBox="0 0 720 470" role="img" aria-label="Request flow through a vertical slice" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="tbm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/>
    </marker>
  </defs>
  <rect x="250" y="18" width="220" height="40" rx="20" fill="var(--tbm-dgm-surface-3)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="360" y="43" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">HTTP request</text>
  <!-- Router -->
  <rect x="170" y="92" width="380" height="58" rx="10" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)"/>
  <text x="360" y="116" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">router.py (API layer)</text>
  <text x="360" y="135" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">routing · Pydantic DTO validation · JSON serialization</text>
  <!-- Service -->
  <rect x="170" y="182" width="380" height="58" rx="10" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)"/>
  <text x="360" y="206" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">service.py (business layer)</text>
  <text x="360" y="225" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">domain rules · multi-repository orchestration</text>
  <!-- Repository -->
  <rect x="170" y="272" width="380" height="58" rx="10" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)"/>
  <text x="360" y="296" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">repository.py (data-access layer)</text>
  <text x="360" y="315" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">SQLAlchemy CRUD &amp; query building</text>
  <!-- DB -->
  <rect x="230" y="362" width="260" height="54" rx="12" fill="var(--tbm-dgm-data-soft)" stroke="var(--tbm-dgm-data)"/>
  <text x="360" y="386" text-anchor="middle" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">PostgreSQL (prod)</text>
  <text x="360" y="404" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">SQLite (test)</text>
  <!-- External -->
  <rect x="576" y="182" width="128" height="58" rx="10" fill="var(--tbm-dgm-provider-soft)" stroke="var(--tbm-dgm-provider)"/>
  <text x="640" y="206" text-anchor="middle" font-size="12" font-weight="700" fill="var(--tbm-dgm-ink)">External LLM</text>
  <text x="640" y="224" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">providers</text>
  <!-- Arrows -->
  <g stroke="var(--tbm-dgm-arrow)" stroke-width="1.6" fill="none" marker-end="url(#tbm-ah)">
    <path d="M360 58 L360 90"/>
    <path d="M360 150 L360 180"/>
    <path d="M360 240 L360 270"/>
    <path d="M360 330 L360 360"/>
    <path d="M550 211 L574 211"/>
  </g>
  <text x="562" y="203" text-anchor="middle" font-size="10" fill="var(--tbm-dgm-ink-2)">LLM call</text>
</svg>
<template #caption>

The router handles HTTP only, the service holds domain logic and is the only layer that
calls external providers, and the repository is the only layer that queries the database.
`dependencies.py` injects the service and a scoped session into the router via FastAPI
`Depends`.

</template>
</Figure>

1. **Router layer (`router.py`)**: parses HTTP requests, checks authorization, validates
   payloads with Pydantic schemas (`schemas.py`), and returns serialized JSON. It must not
   contain raw database queries or coordinate multiple repositories.
2. **Service layer (`service.py`)**: holds business logic. Coordinates repositories, applies
   domain checks, builds prompt messages, and calls external LLM adapters. It does not
   depend on HTTP types (no `Request` or `JSONResponse`).
3. **Repository layer (`repository.py`)**: runs database queries, updates, and deletes
   using SQLAlchemy 2.0 `select()` statements and returns ORM entities instead of Pydantic
   schemas. A few slices (`chat_message`, `chat_session`, `audit`, `rag`) also include a
   `repository_async.py` for the async paths described in the persistence guide. ORM classes
   are defined in `core/persistence/models/`, and each slice's `models.py` re-exports them.
4. **Dependencies (`dependencies.py`)**: defines FastAPI `Depends` factories that inject
   repositories, services, and scoped database sessions into routers.

## 4. Initialization and Seeding (`src/main.py`)

`main.py` bootstraps the FastAPI application:

- Configures CORS middleware based on authorized origins.
- Adds the structured request-logging middleware.
- Includes every domain slice's router.
- Runs startup tasks in the lifespan handler:
  1. Ensures the local storage directories exist (`ensure_storage_directories`).
  2. Seeds minimal bootstrap records if missing: built-in `Provider` rows and default
     `PromptTemplate`s (models are discovered live instead of seeded). Seeding is
     best-effort; a failure is logged without aborting startup.

Schema migrations are applied separately through Alembic (`alembic upgrade head`), not by
`main.py` at boot.
