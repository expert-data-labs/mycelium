"""FastAPI application entry point: `uvicorn mycelium.main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mycelium.api import graphs, health, messages, nodes
from mycelium.api.errors import register_error_handlers
from mycelium.db.session import dispose_engine


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(title="Mycelium API", version="0.1.0", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(graphs.router)
    app.include_router(nodes.router)
    app.include_router(messages.router)
    return app


app = create_app()
