import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.db.session import get_db
from app.main import app
from pathlib import Path


@pytest.fixture
def engine(tmp_path):
    # This fixture never reads DATABASE_URL. Each test owns a new SQLite file.
    db_engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite3'}",
                              connect_args={"check_same_thread": False})

    @event.listens_for(db_engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with db_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def db_session(engine):
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


@pytest.fixture
def client(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app, headers={"X-Privacy-Consent": "true"}) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
