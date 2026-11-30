"""Smoke-тест: приложение поднимается и отвечает на /health."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_returns_ok() -> None:
    app = create_app(Settings(database_url="sqlite+pysqlite:///:memory:"))

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
