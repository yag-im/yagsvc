"""Liveness and readiness probe endpoints.

Liveness reflects process responsiveness only and never touches external
dependencies. Readiness additionally verifies database connectivity so that a
database outage drains traffic instead of triggering pod restarts.
"""

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from yagsvc.api.dependencies import SessionDep

logger = logging.getLogger("yagsvc.health")

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Liveness probe", status_code=status.HTTP_200_OK, operation_id="liveness")
async def liveness() -> dict[str, str]:
    """Report process liveness without checking external dependencies."""
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe", operation_id="readiness")
def readiness(db: SessionDep, response: Response) -> dict[str, str]:
    """Report readiness, including database connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db.rollback()
        logger.warning("readiness_check_failed", extra={"dependency": "database"})
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}
