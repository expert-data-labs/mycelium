"""Real Postgres for integration tests, via Testcontainers.

One container per test session; migrations run once; each test makes its own graph, so tests
don't need cleanup. If Docker isn't running, the integration tests are skipped, not failed.
"""

import os
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db.session import get_engine, get_sessionmaker
from mycelium.main import create_app
from mycelium.settings import get_settings

API_DIR = Path(__file__).resolve().parents[2]
RunDb = Callable[[Callable[[AsyncSession], Awaitable[Any]]], Any]


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer("postgres:17-alpine", driver="psycopg")
        container.start()
    except Exception as exc:  # Docker not available
        pytest.skip(f"Docker unavailable, skipping integration tests: {exc}")
    try:
        yield str(container.get_connection_url())
    finally:
        container.stop()


@pytest.fixture(scope="session")
def client(database_url: str) -> Iterator[TestClient]:
    os.environ["DATABASE_URL"] = database_url  # env beats .env in pydantic-settings
    _clear_caches()
    command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")
    # One TestClient for the session: the engine is bound to its event loop.
    with TestClient(create_app()) as c:
        yield c
    _clear_caches()


@pytest.fixture
def run_db(client: TestClient) -> RunDb:
    """Run an async function with a fresh session on the TestClient's event loop."""

    def runner(fn: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
        async def go() -> Any:
            async with get_sessionmaker()() as session:
                return await fn(session)

        assert client.portal is not None
        return client.portal.call(go)

    return runner
