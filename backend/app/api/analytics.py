
import logging

from fastapi import APIRouter, HTTPException

from app.services.analytics_service import (
    get_analytics_summary,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/analytics",
    tags=["Analytics"],
)


@router.get("/summary")
def analytics_summary():
    """
    Return aggregated execution telemetry
    for the KAIRO workspace.
    """

    try:
        return get_analytics_summary()

    except Exception as exc:

        logger.error(
            "Analytics aggregation failed: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Analytics data is temporarily unavailable."
            ),
        ) from exc
