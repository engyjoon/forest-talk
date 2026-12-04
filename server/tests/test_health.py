import logging
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.api import health


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    # 상태만 내보내고 버전·경로 같은 내부 정보는 넣지 않는다.
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"


def test_health_unavailable_when_db_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_ping(conn: sqlite3.Connection) -> int:
        raise sqlite3.OperationalError("unable to open database file /secret/path.db")

    monkeypatch.setattr(health, "ping", broken_ping)
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "secret" not in response.text


def test_health_unavailable_when_schema_version_differs(client: TestClient) -> None:
    client.app.state.db.schema_version = 999
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_api_docs_are_not_served(client: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_access_log_is_disabled(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    # 접속 로그에는 클라이언트 IP와 쿼리 문자열이 남으므로 꺼져 있어야 한다.
    access = logging.getLogger("uvicorn.access")
    assert access.disabled
    assert not access.propagate
    with caplog.at_level(logging.DEBUG):
        # Uvicorn 접속 로그와 같은 모양. TestClient는 Uvicorn을 거치지 않아 직접 남긴다.
        access.info(
            '%s - "%s %s HTTP/%s" %d', "203.0.113.7:5000", "GET", "/api/x?token=example", "1.1", 200
        )
    assert "203.0.113.7" not in caplog.text
    assert "token=example" not in caplog.text
