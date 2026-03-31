from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.db import run_db_healthcheck

router = APIRouter(tags=["health"])


@router.get("/health")
def healthcheck() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.environment,
    }


@router.get("/health/db")
def database_healthcheck() -> dict[str, str]:
    try:
        run_db_healthcheck()
    except Exception as exc:  # pragma: no cover - depends on runtime environment
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database_unavailable",
        ) from exc

    return {"status": "ok", "database": "up"}
