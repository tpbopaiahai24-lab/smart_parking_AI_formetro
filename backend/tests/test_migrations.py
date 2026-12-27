from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect


def test_migration_round_trip(engine):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        assert "parking_slots" in inspect(connection).get_table_names()
        command.downgrade(config, "base")
        assert "parking_slots" not in inspect(connection).get_table_names()
        command.upgrade(config, "head")
        assert "parking_slots" in inspect(connection).get_table_names()
        command.check(config)
