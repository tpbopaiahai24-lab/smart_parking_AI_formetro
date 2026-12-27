"""Read-only connection check. Run from the backend directory."""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.db.session import postgres_engine


def main() -> int:
    try:
        engine = postgres_engine()
    except (ValueError, ImportError):
        print("Database is not configured or the PostgreSQL driver is unavailable.")
        return 1
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        print("PostgreSQL connection verified.")
        return 0
    except SQLAlchemyError:
        print("PostgreSQL connection failed. Check the connection settings and network.")
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
