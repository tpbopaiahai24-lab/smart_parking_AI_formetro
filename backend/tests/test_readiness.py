from sqlalchemy import create_engine
from app.services import readiness


def test_ready_with_migrated_database(client, engine, monkeypatch):
    # Use a separate engine for the check because the readiness service disposes it.
    check_engine = create_engine(engine.url)
    monkeypatch.setattr(readiness, "postgres_engine", lambda: check_engine)
    response = client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"database": "available", "schema": "current"}


def test_ready_with_empty_database(client, tmp_path, monkeypatch):
    monkeypatch.setattr(readiness, "postgres_engine",
                        lambda: create_engine(f"sqlite:///{tmp_path / 'empty.sqlite3'}"))
    response = client.get("/api/ready")
    assert response.status_code == 503
    assert response.json()["schema"] == "pending"


def test_ready_when_database_unavailable(client, monkeypatch):
    def unavailable():
        raise ValueError("not configured")
    monkeypatch.setattr(readiness, "postgres_engine", unavailable)
    assert client.get("/api/ready").status_code == 503
    assert client.get("/api/health").status_code == 200
