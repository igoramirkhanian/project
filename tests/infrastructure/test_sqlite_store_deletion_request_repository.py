import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.store import Store
from domain.store_deletion_request import StoreDeletionRequest
from infrastructure.sqlite_store_deletion_request_repository import (
    SQLiteStoreDeletionRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_repositories(database_path):
    stores = SQLiteStoreRepository(database_path)
    requests = SQLiteStoreDeletionRequestRepository(database_path)
    return stores, requests


def create_request(store_id, email="shop@example.com"):
    now = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    return StoreDeletionRequest.create(
        operation_id=uuid4(),
        store_id=store_id,
        email=email,
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_save_and_get_by_operation_id(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())

    requests.save(request)

    assert requests.get_by_operation_id(request.operation_id) == request


def test_get_by_operation_id_returns_none_for_unknown_operation(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")

    assert requests.get_by_operation_id(uuid4()) is None


def test_get_pending_by_store_id(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())
    requests.save(request)

    assert requests.get_pending_by_store_id(request.store_id) == request


def test_get_confirmed_by_store_id(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    requests.save(request)
    requests.update(confirmed)

    assert requests.get_confirmed_by_store_id(request.store_id) == confirmed


def test_get_pending_by_email_normalizes_email(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())
    requests.save(request)

    assert requests.get_pending_by_email(" SHOP@EXAMPLE.COM ") == request


def test_get_confirmed_by_email(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    requests.save(request)
    requests.update(confirmed)

    assert requests.get_confirmed_by_email("shop@example.com") == confirmed


def test_update_deletion_request(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())
    requests.save(request)

    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    requests.update(confirmed)

    assert requests.get_by_operation_id(request.operation_id) == confirmed
    assert requests.get_pending_by_store_id(request.store_id) is None


def test_only_one_pending_request_per_store(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    store_id = uuid4()

    requests.save(create_request(store_id))

    with pytest.raises(sqlite3.IntegrityError):
        requests.save(create_request(store_id))


def test_new_pending_request_allowed_after_confirmation(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    store_id = uuid4()
    first = create_request(store_id)
    requests.save(first)

    requests.update(first.mark_confirmed(first.created_at + timedelta(minutes=5)))
    second = create_request(store_id)
    requests.save(second)

    assert requests.get_pending_by_store_id(store_id) == second


def test_operation_id_must_be_unique(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    first = create_request(uuid4())
    requests.save(first)

    second = replace(
        create_request(uuid4()),
        operation_id=first.operation_id,
    )

    with pytest.raises(sqlite3.IntegrityError):
        requests.save(second)


def test_request_does_not_require_existing_store(tmp_path):
    _, requests = create_repositories(tmp_path / "deletion.db")
    request = create_request(uuid4())

    requests.save(request)

    assert requests.get_by_operation_id(request.operation_id) == request


def test_confirmed_request_survives_store_deletion(tmp_path):
    database_path = tmp_path / "deletion.db"
    stores, requests = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    request = create_request(store.id, store.email or "shop@example.com")
    requests.save(request)
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    requests.update(confirmed)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute(
            "DELETE FROM stores WHERE id = ?",
            (str(store.id),),
        )

    assert stores.get_by_id(store.id) is None
    assert requests.get_confirmed_by_email(confirmed.email) == confirmed


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "deletion.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    requests = SQLiteStoreDeletionRequestRepository(
        database_path,
        unit_of_work,
    )
    store = Store.create()
    request = create_request(store.id, store.email or "shop@example.com")

    with unit_of_work.transaction():
        stores.save(store)
        requests.save(request)
        assert requests.get_by_operation_id(request.operation_id) == request

    assert requests.get_by_operation_id(request.operation_id) == request


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "deletion.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    requests = SQLiteStoreDeletionRequestRepository(
        database_path,
        unit_of_work,
    )
    store = Store.create()
    request = create_request(store.id, store.email or "shop@example.com")

    with pytest.raises(ValueError), unit_of_work.transaction():
        stores.save(store)
        requests.save(request)
        raise ValueError("Test rollback")

    assert requests.get_by_operation_id(request.operation_id) is None
    assert stores.get_by_id(store.id) is None


def test_migration_preserves_existing_deletion_requests(tmp_path):
    database_path = tmp_path / "legacy_deletion.db"
    request = create_request(uuid4())
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("""
            CREATE TABLE store_deletion_requests (
                id TEXT PRIMARY KEY,
                operation_id TEXT NOT NULL UNIQUE,
                store_id TEXT NOT NULL,
                email TEXT NOT NULL,
                challenge_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0
                    CHECK (failed_attempts >= 0),
                status TEXT NOT NULL
                    CHECK (status IN (
                        'pending', 'confirmed', 'expired', 'locked'
                    )),
                confirmed_at TEXT
            )
        """)
        connection.execute("""
            CREATE UNIQUE INDEX idx_store_deletion_one_pending_per_store
            ON store_deletion_requests(store_id)
            WHERE status = 'pending'
        """)
        connection.execute("""
            CREATE INDEX idx_store_deletion_email_status
            ON store_deletion_requests(email, status, created_at)
        """)
        connection.execute(
            """
            INSERT INTO store_deletion_requests (
                id, operation_id, store_id, email, challenge_hash,
                expires_at, created_at, failed_attempts, status,
                confirmed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            SQLiteStoreDeletionRequestRepository._to_values(confirmed),
        )

    requests = SQLiteStoreDeletionRequestRepository(database_path)

    assert requests.get_by_operation_id(confirmed.operation_id) == confirmed
    assert requests.get_confirmed_by_email(confirmed.email) == confirmed

    with closing(sqlite3.connect(database_path)) as connection, connection:
        schema = connection.execute("""
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'store_deletion_requests'
        """).fetchone()[0]

    assert "'completed'" in schema


def test_save_and_get_completed_request(tmp_path):
    _, requests = create_repositories(tmp_path / "completed.db")
    request = create_request(uuid4())
    requests.save(request)

    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    requests.update(confirmed)

    completed = confirmed.mark_completed()
    requests.update(completed)

    assert requests.get_completed_by_email(completed.email) == completed
    assert requests.get_confirmed_by_email(completed.email) is None


def test_migration_recreates_indexes_and_pending_constraint(tmp_path):
    database_path = tmp_path / "legacy_indexes.db"
    first = create_request(uuid4())

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("""
            CREATE TABLE store_deletion_requests (
                id TEXT PRIMARY KEY,
                operation_id TEXT NOT NULL UNIQUE,
                store_id TEXT NOT NULL,
                email TEXT NOT NULL,
                challenge_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0
                    CHECK (failed_attempts >= 0),
                status TEXT NOT NULL
                    CHECK (status IN (
                        'pending', 'confirmed', 'expired', 'locked'
                    )),
                confirmed_at TEXT
            )
        """)
        connection.execute(
            """
            INSERT INTO store_deletion_requests (
                id, operation_id, store_id, email, challenge_hash,
                expires_at, created_at, failed_attempts, status,
                confirmed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            SQLiteStoreDeletionRequestRepository._to_values(first),
        )

    requests = SQLiteStoreDeletionRequestRepository(database_path)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        indexes = {row[0] for row in connection.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'index'
                  AND tbl_name = 'store_deletion_requests'
            """)}

    assert "idx_store_deletion_one_pending_per_store" in indexes
    assert "idx_store_deletion_email_status" in indexes

    second = create_request(first.store_id)

    with pytest.raises(sqlite3.IntegrityError):
        requests.save(second)


def test_existing_completed_schema_skips_migration(tmp_path):
    database_path = tmp_path / "completed_schema.db"

    SQLiteStoreDeletionRequestRepository(database_path)
    repository = SQLiteStoreDeletionRequestRepository(database_path)

    assert repository.database_path == str(database_path)


def test_constructor_rolls_back_when_index_creation_fails(tmp_path):
    database_path = tmp_path / "invalid_schema.db"

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("""
            CREATE TABLE store_deletion_requests (
                id TEXT PRIMARY KEY,
                status TEXT CHECK (status IN ('completed')),
                created_at TEXT
            )
        """)

    with pytest.raises(sqlite3.OperationalError, match="store_id"):
        SQLiteStoreDeletionRequestRepository(database_path)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        schema = connection.execute("""
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'store_deletion_requests'
        """).fetchone()[0]

    assert "store_deletion_requests_new" not in schema


def test_get_by_email_returns_none_for_blank_email(tmp_path):
    _, requests = create_repositories(tmp_path / "blank_email.db")

    assert requests.get_pending_by_email("   ") is None
    assert requests.get_confirmed_by_email("  ") is None
    assert requests.get_completed_by_email("") is None
