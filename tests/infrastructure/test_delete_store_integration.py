import sqlite3
from contextlib import closing
from uuid import UUID, uuid4

from application.delete_store_use_case import DeleteStoreUseCase
from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
)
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


def test_delete_store_removes_database_records_and_only_its_vault_key(
    tmp_path,
):
    database_path = tmp_path / "stores.db"
    vault_directory = tmp_path / "vault"

    create_database(database_path)

    selected_store_id = str(uuid4())
    another_store_id = str(uuid4())

    selected_credential_id = str(uuid4())
    another_credential_id = str(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        seed_store(connection, selected_store_id)
        seed_store(connection, another_store_id)

        connection.execute(
            "INSERT INTO email_outbox (recipient_email) VALUES (?)",
            ("notification@example.com",),
        )

    vault = EncryptedStoreCredentialVault(vault_directory)

    vault.save(
        selected_store_id,
        selected_credential_id,
        "selected-test-secret",
        "https://selected.example.com",
    )
    vault.save(
        another_store_id,
        another_credential_id,
        "another-test-secret",
        "https://another.example.com",
    )

    repository = SQLiteStoreDeletionRepository(SQLiteUnitOfWork(database_path))
    use_case = DeleteStoreUseCase(
        repository=repository,
        credential_vault=vault,
    )

    assert use_case.execute(UUID(selected_store_id)) is True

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

    assert vault.get(selected_store_id) is None

    remaining_credential = vault.get(another_store_id)
    assert remaining_credential is not None
    assert remaining_credential.api_key == "another-test-secret"
    assert remaining_credential.credential_id == another_credential_id

    assert len(vault.list_stores()) == 1
    assert vault.list_stores()[0].store_id == another_store_id
