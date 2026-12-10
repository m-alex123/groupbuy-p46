from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_returns_200_when_db_connected(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_db_unavailable(client: TestClient) -> None:
    from app.core.db import get_db

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("DB unreachable")

    def _broken_db():
        yield BrokenSession()

    client.app.dependency_overrides[get_db] = _broken_db
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "database": "unavailable"}
