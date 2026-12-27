"""Read-only readiness checks for the API's database and schema."""
from pathlib import Path
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.db.session import postgres_engine

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def database_readiness():
    engine = None
    try:
        engine = postgres_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            current = set(MigrationContext.configure(connection).get_current_heads())
        expected = set(ScriptDirectory(str(MIGRATIONS)).get_heads())
        return {"database": "available", "schema": "current" if current == expected else "pending"}
    except (ValueError, ImportError, SQLAlchemyError):
        return {"database": "unavailable", "schema": "unknown"}
    finally:
        if engine is not None:
            engine.dispose()
