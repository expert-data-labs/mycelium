"""FastAPI application entry point: `uvicorn mycelium.main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mycelium.api import health
from mycelium.db.session import dispose_engine


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(title="Mycelium API", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    return app


app = create_app()
