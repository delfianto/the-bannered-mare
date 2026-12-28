"""Health and readiness check API endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from src.core.persistence import DbSession
from src.health.service import HealthService

router = APIRouter(prefix="/health", tags=["health"])


def get_health_service(db: DbSession) -> HealthService:
    return HealthService(db)


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]


@router.get("", status_code=status.HTTP_200_OK)
def get_health_status(service: HealthServiceDep):
    """Get application health and catalog readiness status."""
    db_ok = service.get_db_status()
    storage_ok = service.get_storage_status()
    catalog_status, catalog_error = (
        service.get_catalog_status() if db_ok else ("error", "Database unavailable.")
    )

    is_healthy = db_ok and storage_ok and catalog_status == "ok"

    content: dict[str, str] = {
        "status": "healthy" if is_healthy else "unhealthy",
        "database": "ok" if db_ok else "error",
        "storage": "ok" if storage_ok else "error",
        "catalog": catalog_status,
    }
    if catalog_error is not None:
        content["catalog_error"] = catalog_error

    if is_healthy:
        return content
    return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=content)
