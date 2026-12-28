"""Health and readiness check service."""

import os

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.persistence.models import CatalogBootstrapState, ModelFamily, PromptTemplate, Provider

CATALOG_STAGE_NAME = "catalog"


class HealthService:
    """Service for health and catalog readiness checks."""

    def __init__(self, db: Session):
        self.db = db

    def get_db_status(self) -> bool:
        """Check database connection status."""
        try:
            _ = self.db.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def get_storage_status(self) -> bool:
        """Check if storage directory is accessible and writable."""
        try:
            if not os.path.exists(settings.storage_path):
                return False
            test_file = os.path.join(settings.storage_path, ".health_check")
            with open(test_file, "w") as f:
                f.write("ok")
            os.remove(test_file)
            return True
        except Exception:
            return False

    def get_catalog_status(self) -> tuple[str, str | None]:
        """Return ``(status, error)`` reflecting coordinated catalog initialization."""
        try:
            state = self.db.get(CatalogBootstrapState, CATALOG_STAGE_NAME)
            if state is None:
                return "incomplete", "Catalog initialization has not run."
            if state.status == "failed":
                return "failed", state.error or "Catalog initialization failed."
            if state.status != "ready":
                return state.status, "Catalog initialization is still in progress."

            has_provider = self.db.execute(select(Provider.id).limit(1)).first() is not None
            has_family = self.db.execute(select(ModelFamily.id).limit(1)).first() is not None
            has_default_tpl = (
                self.db.execute(
                    select(PromptTemplate.id).where(PromptTemplate.is_default.is_(True)).limit(1)
                ).first()
                is not None
            )
            if not (has_provider and has_family and has_default_tpl):
                return "incomplete", "Required catalog defaults are missing."
            return "ok", None
        except Exception as exc:
            return "error", str(exc)
