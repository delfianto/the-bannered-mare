"""PostgreSQL integration tests for concurrent catalog seeding & readiness (BE-07)."""

from __future__ import annotations

import concurrent.futures
import os
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from src.core.persistence.enums import ProviderType
from src.core.persistence.models import Provider
from src.fixtures.service import FixtureService, seed_database
from src.health.service import HealthService

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


def _pg_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL not set to a PostgreSQL instance")
    return url


def test_pg_concurrent_seed_failure_recovery_and_custom_value_preservation() -> None:
    url = _pg_url()
    engine = sa.create_engine(url, poolclass=NullPool)
    session_local = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def _run_seed() -> None:
        with session_local() as s:
            FixtureService(s).seed_database()

    try:
        # Four concurrent workers race to initialize the catalog; advisory lock serializes.
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(_run_seed) for _ in range(4)]
            for fut in futures:
                fut.result()

        with session_local() as s:
            types = list(s.execute(sa.select(Provider.provider_type)).scalars().all())
            assert len(types) == len(set(types)), "duplicate providers created under race"
            assert HealthService(s).get_catalog_status() == ("ok", None)

            # Customize a provider base URL and rerun seeding -> custom URL survives.
            ollama = (
                s.execute(sa.select(Provider).where(Provider.provider_type == ProviderType.OLLAMA))
                .scalars()
                .first()
            )
            assert ollama is not None
            ollama.base_url = "http://custom-ollama.local:11434"
            s.commit()

        # Simulate a failed seed stage -> readiness reports failed across independent sessions.
        with (
            patch("src.fixtures.service.seed_prompt_templates", side_effect=RuntimeError("boom")),
            session_local() as s1,
            pytest.raises(RuntimeError, match="boom"),
        ):
            seed_database(s1, strict=True)

        with session_local() as s_obs1, session_local() as s_obs2:
            assert HealthService(s_obs1).get_catalog_status() == ("failed", "boom")
            assert HealthService(s_obs2).get_catalog_status() == ("failed", "boom")

        # Recovery rerun restores ready state AND preserves customized Ollama endpoint.
        with session_local() as s_rec:
            seed_database(s_rec, strict=True)
            assert HealthService(s_rec).get_catalog_status() == ("ok", None)
            ollama = (
                s_rec.execute(
                    sa.select(Provider).where(Provider.provider_type == ProviderType.OLLAMA)
                )
                .scalars()
                .first()
            )
            assert ollama is not None
            assert ollama.base_url == "http://custom-ollama.local:11434"
    finally:
        engine.dispose()
