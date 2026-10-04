"""Health endpoint, with the database check stubbed.

A real-Postgres integration test arrives in M1 alongside Testcontainers.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from mycelium.api.health import check_database
from mycelium.main import create_app


def _client(db_ok: bool) -> Iterator[TestClient]:
    app = create_app()

    async def fake_check() -> bool:
        return db_ok

    app.dependency_overrides[check_database] = fake_check
    yield TestClient(app)


@pytest.fixture
def healthy_client() -> Iterator[TestClient]:
    yield from _client(db_ok=True)


@pytest.fixture
def db_down_client() -> Iterator[TestClient]:
    yield from _client(db_ok=False)


def test_health_ok_when_database_reachable(healthy_client: TestClient) -> None:
    res = healthy_client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "connected"}


def test_health_503_when_database_unreachable(db_down_client: TestClient) -> None:
    res = db_down_client.get("/health")
    assert res.status_code == 503
    assert res.json() == {"status": "degraded", "database": "unreachable"}
