import sqlite3
from contextlib import closing
from uuid import UUID, uuid4

import pytest

from infrastructure.sqlite_store_deletion_repository import (
    SQLiteStoreDeletionRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

RELATED_TABLES = (
    "credential_rotation_requests",
    "credential_recovery_requests",
    "store_registration_requests",
    "store_credentials",
    "purchases",
    "bonus_ledger",
    "bonus_ledger_metadata",
    "bonus_calculations",
    "client_bonus_balances",
)


def create_database(database_path):
    foreign_key_tables = (
        "credential_rotation_requests",
        "credential_recovery_requests",
        "store_registration_requests",
        "store_credentials",
    )

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            CREATE TABLE stores (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)

        for table in RELATED_TABLES:
            foreign_key = (
                ", FOREIGN KEY (store_id) REFERENCES stores(id)"
                if table in foreign_key_tables
                else ""
            )

            connection.execute(f"""
                CREATE TABLE {table} (
                    id INTEGER PRIMARY KEY,
                    store_id TEXT NOT NULL
                    {foreign_key}
                )
                """)

        connection.execute("""
            CREATE TABLE email_outbox (
                id INTEGER PRIMARY KEY,
                recipient_email TEXT NOT NULL
            )
        """)


def seed_store(connection, store_id):
    connection.execute(
        "INSERT INTO stores (id, name) VALUES (?, ?)",
        (store_id, f"Store {store_id}"),
    )

    for table in RELATED_TABLES:
        connection.execute(
            f"INSERT INTO {table} (store_id) VALUES (?)",
            (store_id,),
        )


def count_rows(connection, table, store_id):
    return connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE store_id = ?",
        (store_id,),
    ).fetchone()[0]


def test_delete_store_removes_only_selected_store_data(tmp_path):
    database_path = tmp_path / "stores.db"
    create_database(database_path)

    selected_store_id = str(uuid4())
    another_store_id = str(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        seed_store(connection, selected_store_id)
        seed_store(connection, another_store_id)

        connection.execute(
            "INSERT INTO email_outbox (recipient_email) VALUES (?)",
            ("notification@example.com",),
        )

    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreDeletionRepository(unit_of_work)

    assert repository.delete_store(UUID(selected_store_id)) is True

    with closing(sqlite3.connect(database_path)) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM stores WHERE id = ?",
                (selected_store_id,),
            ).fetchone()[0]
            == 0
        )

        assert (
            connection.execute(
                "SELECT COUNT(*) FROM stores WHERE id = ?",
                (another_store_id,),
            ).fetchone()[0]
            == 1
        )

        for table in RELATED_TABLES:
            assert count_rows(connection, table, selected_store_id) == 0
            assert count_rows(connection, table, another_store_id) == 1

        assert (
            connection.execute("SELECT COUNT(*) FROM email_outbox").fetchone()[0] == 1
        )

    assert unit_of_work.connection is None


def test_delete_missing_store_returns_false_without_changes(tmp_path):
    database_path = tmp_path / "stores.db"
    create_database(database_path)

    existing_store_id = str(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        seed_store(connection, existing_store_id)

    repository = SQLiteStoreDeletionRepository(SQLiteUnitOfWork(database_path))

    assert repository.delete_store(uuid4()) is False

    with closing(sqlite3.connect(database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == 1

        for table in RELATED_TABLES:
            assert count_rows(connection, table, existing_store_id) == 1


def test_delete_store_rolls_back_all_changes_on_failure(tmp_path):
    database_path = tmp_path / "stores.db"
    create_database(database_path)

    store_id = str(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        seed_store(connection, store_id)

        connection.execute("""
            CREATE TRIGGER prevent_store_deletion
            BEFORE DELETE ON stores
            BEGIN
                SELECT RAISE(ABORT, 'simulated deletion failure');
            END
        """)

    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreDeletionRepository(unit_of_work)

    with pytest.raises(sqlite3.IntegrityError):
        repository.delete_store(UUID(store_id))

    with closing(sqlite3.connect(database_path)) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM stores WHERE id = ?",
                (store_id,),
            ).fetchone()[0]
            == 1
        )

        for table in RELATED_TABLES:
            assert count_rows(connection, table, store_id) == 1

    assert unit_of_work.connection is None


def test_delete_store_supports_partial_database_schema(tmp_path):
    database_path = tmp_path / "partial_stores.db"
    store_id = str(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            CREATE TABLE stores (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE store_credentials (
                id INTEGER PRIMARY KEY,
                store_id TEXT NOT NULL,
                FOREIGN KEY (store_id) REFERENCES stores(id)
            )
        """)

        connection.execute("""
            CREATE TABLE store_registration_requests (
                id INTEGER PRIMARY KEY,
                store_id TEXT NOT NULL,
                FOREIGN KEY (store_id) REFERENCES stores(id)
            )
        """)

        connection.execute("""
            CREATE TABLE purchases (
                id INTEGER PRIMARY KEY,
                store_id TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE email_outbox (
                id INTEGER PRIMARY KEY,
                recipient_email TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE store_deletion_requests (
                id INTEGER PRIMARY KEY,
                store_id TEXT NOT NULL
            )
        """)

        connection.execute(
            "INSERT INTO stores (id, name) VALUES (?, ?)",
            (store_id, "Partial Store"),
        )

        for table in (
            "store_credentials",
            "store_registration_requests",
            "purchases",
            "store_deletion_requests",
        ):
            connection.execute(
                f"INSERT INTO {table} (store_id) VALUES (?)",
                (store_id,),
            )

        connection.execute(
            "INSERT INTO email_outbox (recipient_email) VALUES (?)",
            ("notification@example.com",),
        )

    repository = SQLiteStoreDeletionRepository(SQLiteUnitOfWork(database_path))

    assert repository.delete_store(UUID(store_id)) is True

    with closing(sqlite3.connect(database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == 0

        for table in (
            "store_credentials",
            "store_registration_requests",
            "purchases",
        ):
            assert (
                connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
            )

        assert (
            connection.execute("SELECT COUNT(*) FROM email_outbox").fetchone()[0] == 1
        )

        assert (
            connection.execute(
                "SELECT COUNT(*) FROM store_deletion_requests"
            ).fetchone()[0]
            == 1
        )
