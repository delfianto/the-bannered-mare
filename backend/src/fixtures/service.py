"""Service for coordinated, idempotent database seeding and bootstrap state tracking."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.logging import get_logger
from src.core.persistence.base_model import utc_now
from src.core.persistence.models import CatalogBootstrapState
from src.fixtures.seed_model_families import seed_model_families
from src.fixtures.seed_models import seed_models
from src.fixtures.seed_prompt_templates import seed_prompt_templates
from src.fixtures.seed_providers import seed_providers
from src.model.repository import ModelRepository
from src.model_family.repository import ModelFamilyRepository
from src.prompt_template.repository import PromptTemplateRepository
from src.provider.repository import ProviderRepository

logger = get_logger(__name__)

CATALOG_STAGE_NAME = "catalog"
# Stable 64-bit PostgreSQL advisory lock key serializing catalog seeding across workers.
SEED_ADVISORY_LOCK_KEY = 74_291_820_411


def _set_bootstrap_state(db: Session, status: str, error: str | None = None) -> None:
    row = db.get(CatalogBootstrapState, CATALOG_STAGE_NAME)
    if row is None:
        row = CatalogBootstrapState(
            name=CATALOG_STAGE_NAME,
            status=status,
            error=error,
            updated_at=utc_now(),
        )
        db.add(row)
    else:
        row.status = status
        row.error = error
        row.updated_at = utc_now()
    db.commit()


@contextmanager
def _catalog_seed_lock(db: Session) -> Iterator[None]:
    """Serialize catalog initialization across workers via a PostgreSQL advisory lock."""
    is_pg = db.get_bind().dialect.name == "postgresql"
    if not is_pg:
        yield
        return

    db.execute(text("SELECT pg_advisory_lock(:key)"), {"key": SEED_ADVISORY_LOCK_KEY})
    db.commit()
    try:
        yield
    finally:
        try:
            db.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": SEED_ADVISORY_LOCK_KEY})
            db.commit()
        except Exception:
            db.rollback()
            logger.warning("catalog_seed_lock_release_failed", exc_info=True)


class FixtureService:
    """Service to handle database seeding and fixture management."""

    def __init__(self, db: Session):
        self.db = db
        self.provider_repo = ProviderRepository(db)
        self.family_repo = ModelFamilyRepository(db)
        self.template_repo = PromptTemplateRepository(db)
        self.model_repo = ModelRepository(db)

    def _verify_required_catalog(self) -> None:
        missing: list[str] = []
        if not self.provider_repo.find_all():
            missing.append("providers")
        if not self.family_repo.find_all():
            missing.append("model_families")
        if self.template_repo.find_default() is None:
            missing.append("default_prompt_template")
        if missing:
            raise RuntimeError(
                f"Catalog seeding incomplete; missing required data: {', '.join(missing)}"
            )

    def seed_database(self) -> None:
        """Seed default catalog data under a cross-worker lock and record readiness."""
        with _catalog_seed_lock(self.db):
            logger.info("starting_database_seeding")
            _set_bootstrap_state(self.db, "pending", None)
            try:
                seed_providers(self.provider_repo)
                seed_model_families(self.family_repo)
                seed_models(self.model_repo, self.family_repo, self.provider_repo)
                seed_prompt_templates(self.template_repo)
                self._verify_required_catalog()
            except Exception as exc:
                self.db.rollback()
                _set_bootstrap_state(self.db, "failed", str(exc)[:1000])
                raise

            _set_bootstrap_state(self.db, "ready", None)
            logger.info("database_seeding_completed")
            self._log_provider_status()

    def _log_provider_status(self) -> None:
        providers = self.provider_repo.find_all()
        for p in providers:
            env_var = p.get_env_var_name() or "none"
            logger.info(
                "provider_status",
                provider=p.name,
                configured=p.has_api_key(),
                env_var=env_var,
            )


def seed_database(db: Session | None = None, *, strict: bool = False) -> None:
    """Seed the database with cross-worker coordination.

    Failures are always persisted in ``catalog_bootstrap_state`` so ``/health``
    reports unready across every worker. CLI seeding runs with ``strict=True``
    so startup scripts fail fast before launching workers.
    """
    should_close = False
    if db is None:
        from src.core.persistence import SessionLocal

        db = SessionLocal()
        should_close = True

    try:
        FixtureService(db).seed_database()
    except Exception as exc:
        logger.error("seeding_failed", error=str(exc), exc_info=True)
        if strict:
            raise
        logger.warning(
            "seeding_failed_warning",
            message="Database seeding failed. Readiness endpoint will report incomplete catalog.",
        )
    finally:
        if should_close:
            db.close()


if __name__ == "__main__":
    seed_database(strict=True)
