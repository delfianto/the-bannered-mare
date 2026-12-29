"""Application configuration using Pydantic Settings"""

from pathlib import Path
from typing import Literal, Self

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.core.model_filters import DEFAULT_MODEL_BLACKLIST, DEFAULT_MODEL_VENDOR_BLACKLIST

_ = load_dotenv()

# A relative STORAGE_PATH resolves against the repo root, derived from this file's
# location (backend/src/core/config.py → parents[3]) rather than the process CWD.
# Without this, `just db-seed` (run from the repo root) and the server (run from
# backend/) would resolve "./storage" to different directories.
_REPO_ROOT = Path(__file__).resolve().parents[3]


class LoggingSettings(BaseModel):
    """Logging configuration"""

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    format: Literal["json", "console"] = "json"

    # Persisted audit logging (PostgreSQL). Master switch for the audit writer.
    audit_enabled: bool = True

    # Per-type toggles
    log_http_requests: bool = True
    log_llm_calls: bool = True
    log_errors: bool = True
    log_request_body: bool = False
    log_response_body: bool = False
    redact_api_keys: bool = True


class DatabaseSettings(BaseModel):
    """Database configuration"""

    # Connection Pool
    pool_size: int = Field(default=10, description="Number of persistent connections in the pool")
    max_overflow: int = Field(
        default=20, description="Maximum overflow connections beyond pool_size"
    )
    pool_timeout: int = Field(
        default=30, description="Seconds to wait for a connection from the pool"
    )
    pool_recycle: int = Field(
        default=3600, description="Recycle connections after this many seconds"
    )
    pool_pre_ping: bool = Field(default=True, description="Verify connections before using them")

    # Engine Configuration
    echo: bool = Field(default=False, description="Log all SQL statements")
    echo_pool: bool = Field(default=False, description="Log connection pool checkouts/checkins")


class EmbeddingSettings(BaseModel):
    """Embedding provider configuration.

    Defaults target a local llama.cpp server running EmbeddingGemma (768-dim,
    matching the pinned `embeddings.embedding` column). Selectable via `provider`:
    - `llamacpp` / `openai`: any OpenAI-compatible `/v1/embeddings` endpoint.
    - `ollama`: Ollama's native `/api/embed`.
    - `huggingface`: HF Text Embeddings Inference's native `/embed`. TEI has no
      OpenAI-compatible rerank route (text-embeddings-inference#683), so its
      native dialect is used for both embeddings and (later) reranking.
    """

    provider: Literal["llamacpp", "openai", "ollama", "huggingface"] = "llamacpp"
    model: str = "embeddinggemma"
    dimensions: int = 768
    llamacpp_url: str = "http://localhost:8080"
    huggingface_url: str = "http://localhost:8080"
    ollama_url: str = "http://localhost:11434"
    openai_url: str = "https://api.openai.com/v1"
    openai_key_env: str = "OPENAI_API_KEY"
    # EmbeddingGemma is asymmetric — queries and documents need different prompts.
    # https://ai.google.dev/gemma/docs/embeddinggemma/model_card#prompt_instructions
    query_prefix: str = "task: search result | query: "
    document_prefix: str = "title: none | text: "


class RerankSettings(BaseModel):
    """Cross-encoder reranker over the RAG candidate set.

    Runs on a dedicated HF Text Embeddings Inference instance via its native
    `/rerank` (TEI serves one model per process and has no OpenAI-compatible
    rerank route — text-embeddings-inference#683). Disabled by default.

    When enabled the retriever casts a wide net: it pulls up to `candidates`
    vector hits WITHOUT the vector similarity floor (so the cross-encoder, not
    cosine distance, decides relevance), then keeps hits scoring at least
    `score_threshold` and cuts to `rag.max_results`.
    """

    enabled: bool = False
    huggingface_url: str = "http://localhost:8091"
    model: str = "BAAI/bge-reranker-v2-m3"  # informational; TEI serves a fixed model
    candidates: int = 30
    # Minimum reranker score (0-1, normalized) to keep a hit — this replaces the
    # vector similarity_threshold as the relevance floor whenever reranking is on.
    score_threshold: float = 0.3


class RAGSettings(BaseModel):
    """RAG system configuration"""

    enabled: bool = False
    embedding: EmbeddingSettings = EmbeddingSettings()
    rerank: RerankSettings = RerankSettings()
    chunk_size: int = 500
    chunk_overlap: int = 50
    similarity_threshold: float = 0.3
    max_results: int = 5
    query_messages: int = 2
    vectorize_messages: bool = True

    # --- VectorChord (vchordrq) search tuning ---
    # The embeddings.embedding column is served by a flat VectorChord vchordrq
    # RaBitQ index. These optional knobs are applied per search via `SET LOCAL`
    # (best-effort — ignored if the GUC/extension is absent). Leave as None to
    # use VectorChord's own defaults. `probes` is intentionally not exposed: it
    # only affects IVF (`lists`) indexes, and ours is flat.
    #
    # - vchordrq_epsilon: RaBitQ distance lower-bound conservativeness, range
    #   0.0-4.0 (VectorChord default 1.9). Higher = better recall, slower.
    # - vchordrq_max_scan_tuples: cap on tuples scanned *before* the WHERE
    #   filter. Raise it when the source_type/source_id filters are selective so
    #   the flat scan reaches enough matches to fill `max_results`.
    # - vchordrq_prefilter: VectorChord 1.5+ GUC that filters eligible rows
    #   before RaBitQ scoring when the planner picks `vchordrq` under a
    #   selective `chat_id`/data-bank filter.
    vchordrq_epsilon: float | None = None
    vchordrq_max_scan_tuples: int | None = None
    vchordrq_prefilter: bool | None = None


class ChatSettings(BaseModel):
    """Chat generation coordination settings"""

    generation_claim_ttl_seconds: int = Field(
        default=300,
        ge=1,
        description="Lease duration (seconds) before an abandoned generation claim expires",
    )


class DiscoveryCacheSettings(BaseModel):
    """In-process cache for auto-detected provider model lists (Ollama/LM Studio).

    Named ``discovery_cache`` rather than ``model_cache`` — Pydantic reserves
    the ``model_`` attribute prefix on BaseModel subclasses.
    """

    enabled: bool = True
    ttl_seconds: int = 300


class ModelsDevSettings(BaseModel):
    """Optional community catalog (models.dev) overlay for live discovery metadata."""

    enabled: bool = True
    url: str = "https://models.dev/api.json"
    ttl_seconds: int = 86_400
    timeout_seconds: float = 5.0


class ImageGenSettings(BaseModel):
    """Runtime defaults for image generation (providers live in the providers table).

    Default models are configurable via env vars (``IMAGE_GEN__GOOGLE_DEFAULT_MODEL``,
    ``IMAGE_GEN__OPENAI_DEFAULT_MODEL``, ``IMAGE_GEN__ARLIAI_DEFAULT_MODEL``) so
    switching to newer releases never requires code changes.
    """

    enabled: bool = True
    timeout_seconds: float = 180.0
    default_width: int = 1024
    default_height: int = 1024
    default_steps: int = 20
    default_cfg_scale: float = 6.0
    google_default_model: str = "gemini-nano-banana-3"
    openai_default_model: str = "gpt-image-2.6-sunburst"
    arliai_default_model: str | None = None


# The shipped placeholder database DSN. Convenient as a local/dev default, but its
# password is public knowledge — a production deploy that boots against it is
# effectively unauthenticated, so the production validator on Settings rejects it.
_PLACEHOLDER_DATABASE_URL = "postgresql://user:password@localhost:5432/bannered_mare"


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # Deployment environment. Defaults to "development" so local/test/CI runs and
    # the --reload server keep the convenient insecure defaults; setting
    # ENVIRONMENT=production opts into the secret hardening validator below.
    environment: Literal["development", "production"] = "development"

    # Database
    database_url: str = _PLACEHOLDER_DATABASE_URL
    database: DatabaseSettings = DatabaseSettings()

    # Storage — root directory for all binary/generated files (character & persona
    # avatars, temp uploads, db backups). A relative value resolves against the repo
    # root; in Docker/production set an absolute path, e.g. STORAGE_PATH=/data.
    storage_path: str = Field(default="./storage", validate_default=True)

    @field_validator("storage_path")
    @classmethod
    def _resolve_storage_path(cls, value: str) -> str:
        """Normalize STORAGE_PATH to an absolute path (relative → repo root)."""
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = _REPO_ROOT / path
        return str(path.resolve())

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = ["*"]

    # Logging
    logging: LoggingSettings = LoggingSettings()

    # RAG
    rag: RAGSettings = RAGSettings()

    # Chat generation coordination
    chat: ChatSettings = ChatSettings()

    # Local provider auto-detection
    discovery_cache: DiscoveryCacheSettings = DiscoveryCacheSettings()
    models_dev: ModelsDevSettings = ModelsDevSettings()
    image_gen: ImageGenSettings = ImageGenSettings()
    ollama_host: str | None = Field(
        default=None, description="Initial base URL for the seeded Ollama provider"
    )
    lmstudio_host: str | None = Field(
        default=None, description="Initial base URL for the seeded LM Studio provider"
    )

    # Discovery blacklists. Defaults are reference data in core.model_filters;
    # override wholesale via the MODEL_BLACKLIST / MODEL_VENDOR_BLACKLIST env vars
    # (JSON arrays).
    model_blacklist: list[str] = Field(default_factory=lambda: list(DEFAULT_MODEL_BLACKLIST))
    model_vendor_blacklist: list[str] = Field(
        default_factory=lambda: list(DEFAULT_MODEL_VENDOR_BLACKLIST)
    )

    @model_validator(mode="after")
    def _forbid_insecure_production_defaults(self) -> Self:
        """Refuse to boot in production with an insecure default.

        Only enforced when ENVIRONMENT=production, so it can never break local/test
        runs — but it turns a silently-insecure prod deploy (wildcard CORS, or the
        shipped placeholder DATABASE_URL with its public password) into a loud startup
        failure with an actionable message.
        """
        if self.environment != "production":
            return self
        if "*" in self.cors_origins:
            raise ValueError(
                "Insecure configuration for ENVIRONMENT=production: "
                "CORS_ORIGINS contains '*' — set explicit allowed origins."
            )
        if self.database_url == _PLACEHOLDER_DATABASE_URL:
            raise ValueError(
                "Insecure configuration for ENVIRONMENT=production: "
                "DATABASE_URL is the shipped placeholder — set an explicit DATABASE_URL."
            )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        env_nested_delimiter="__",
        extra="ignore",
    )


# Global settings instance
settings = Settings()
