import sqlite3
from contextlib import closing

import pytest

from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_table(database_path):
    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, value TEXT)")


def test_transaction_commits_changes(tmp_path):
    database_path = tmp_path / "test.db"
    create_table(database_path)
    uow = SQLiteUnitOfWork(database_path)

    with uow.transaction() as connection:
        connection.execute(
            "INSERT INTO items (value) VALUES (?)",
            ("saved",),
        )

    with closing(sqlite3.connect(database_path)) as connection, connection:
        rows = connection.execute("SELECT value FROM items").fetchall()

    assert rows == [("saved",)]
    assert uow.connection is None


def test_transaction_rolls_back_changes(tmp_path):
    database_path = tmp_path / "test.db"
    create_table(database_path)
    uow = SQLiteUnitOfWork(database_path)

    with pytest.raises(ValueError), uow.transaction() as connection:
        connection.execute(
            "INSERT INTO items (value) VALUES (?)",
            ("not saved",),
        )
        raise ValueError("Test error")

    with closing(sqlite3.connect(database_path)) as connection, connection:
        rows = connection.execute("SELECT value FROM items").fetchall()

    assert rows == []
    assert uow.connection is None


def test_transaction_closes_connection(tmp_path):
    database_path = tmp_path / "test.db"
    create_table(database_path)
    uow = SQLiteUnitOfWork(database_path)

    with uow.transaction() as connection:
        pass

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_nested_transaction_is_rejected(tmp_path):
    database_path = tmp_path / "test.db"
    create_table(database_path)
    uow = SQLiteUnitOfWork(database_path)

    with uow.transaction() as connection:
        with pytest.raises(RuntimeError), uow.transaction():
            pass

        assert uow.connection is connection


def test_transaction_enables_foreign_key_constraints(tmp_path):
    database_path = tmp_path / "foreign_keys.db"

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("CREATE TABLE stores (id INTEGER PRIMARY KEY)")
        connection.execute("""
            CREATE TABLE credentials (
                store_id INTEGER NOT NULL,
                FOREIGN KEY (store_id) REFERENCES stores(id)
            )
            """)

    uow = SQLiteUnitOfWork(database_path)

    with uow.transaction() as connection:
        enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        assert enabled == 1

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO credentials (store_id) VALUES (?)",
                (999,),
            )

    assert uow.connection is None
