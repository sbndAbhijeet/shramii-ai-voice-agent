"""Isolate mock calls from the existing local schedule."""

from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from backend.database.postgres import Base, engine
from scripts.seed_data import seed_database


@contextmanager
def demo_sessions():
    """Use connection-local tables and roll back the entire fixture on exit."""
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text("CREATE TEMP TABLE fixture_marker (id integer)"))
            connection.execute(text("SET LOCAL search_path TO pg_temp"))
            Base.metadata.create_all(connection)
            factory = sessionmaker(bind=connection, autoflush=False, join_transaction_mode="create_savepoint")
            seed_database(factory)
            yield factory
        finally:
            transaction.rollback()
