"""`GET /health`: is the API up, and can it reach Postgres?

Returns 200 when everything is fine and 503 when the database is unreachable. Both carry the
same body, so the web app can show *which* part is down. See docs/adr/0001.
"""

import asyncio
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from mycelium.db.session import get_engine
from mycelium.settings import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "unreachable"]


async def check_database() -> bool:
    """Run `SELECT 1` with a short timeout. Overridden in tests."""
    try:
        async with asyncio.timeout(get_settings().db_health_timeout_seconds):
            async with get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
    except Exception:
        logger.warning("database health check failed", exc_info=True)
        return False
    return True


@router.get(
    "/health",
    operation_id="getHealth",
    response_model=HealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "API is up but the database is unreachable",
        }
    },
)
async def health(
    response: Response,
    db_ok: Annotated[bool, Depends(check_database)],
) -> HealthResponse:
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="unreachable")
    return HealthResponse(status="ok", database="connected")
