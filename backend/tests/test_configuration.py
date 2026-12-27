from fastapi.testclient import TestClient
from app.core.config import settings
from app.db.session import postgres_url, session_factory
from app.main import app


def test_local_database_url_preserves_sslmode_disable(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://postgres:secret@localhost:5433/smartpark_demo?sslmode=disable",
    )

    url = postgres_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "disable"


def test_supabase_database_url_requires_ssl(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://postgres:secret@db.example.supabase.co:5432/postgres?sslmode=disable",
    )

    url = postgres_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require"


def test_missing_database_returns_503(monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)
    session_factory.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
            response = client.get("/api/v1/facilities")
            assert response.status_code == 503
            assert response.json() == {"detail": "Database is not configured"}
    finally:
        session_factory.cache_clear()
