import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.credential_recovery_request import CredentialRecoveryRequest
from domain.store import Store
from infrastructure.sqlite_credential_recovery_repository import (
    SQLiteCredentialRecoveryRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_repositories(database_path):
    stores = SQLiteStoreRepository(database_path)
    recoveries = SQLiteCredentialRecoveryRepository(database_path)
    return stores, recoveries


def create_request(store_id):
    now = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    return CredentialRecoveryRequest.create(
        operation_id=uuid4(),
        store_id=store_id,
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_save_and_get_by_operation_id(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)

    recoveries.save(request)

    assert recoveries.get_by_operation_id(request.operation_id) == request


def test_new_request_stores_null_new_key_hash(tmp_path):
    database_path = tmp_path / "recovery.db"
    stores, recoveries = create_repositories(database_path)
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)

    recoveries.save(request)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        row = connection.execute(
            """
            SELECT new_key_hash
            FROM credential_recovery_requests
            WHERE operation_id = ?
            """,
            (str(request.operation_id),),
        ).fetchone()

    assert row == (None,)


def test_get_by_operation_id_returns_none_for_unknown_operation(tmp_path):
    _, recoveries = create_repositories(tmp_path / "recovery.db")

    assert recoveries.get_by_operation_id(uuid4()) is None


def test_get_pending_by_store_id(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)
    recoveries.save(request)

    assert recoveries.get_pending_by_store_id(store.id) == request


def test_get_pending_returns_none_for_unknown_store(tmp_path):
    _, recoveries = create_repositories(tmp_path / "recovery.db")

    assert recoveries.get_pending_by_store_id(uuid4()) is None


def test_update_recovery_request(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)
    recoveries.save(request)

    completed = request.mark_completed(request.created_at + timedelta(minutes=5))
    recoveries.update(completed)

    assert recoveries.get_by_operation_id(request.operation_id) == completed
    assert recoveries.get_pending_by_store_id(store.id) is None


def test_only_one_pending_request_per_store(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)

    recoveries.save(create_request(store.id))

    with pytest.raises(sqlite3.IntegrityError):
        recoveries.save(create_request(store.id))


def test_new_pending_request_allowed_after_completion(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)
    first = create_request(store.id)
    recoveries.save(first)

    recoveries.update(first.mark_completed(first.created_at + timedelta(minutes=5)))
    second = create_request(store.id)
    recoveries.save(second)

    assert recoveries.get_pending_by_store_id(store.id) == second


def test_operation_id_must_be_unique(tmp_path):
    stores, recoveries = create_repositories(tmp_path / "recovery.db")
    store = Store.create()
    stores.save(store)
    first = create_request(store.id)
    recoveries.save(first)

    second = replace(
        create_request(store.id),
        operation_id=first.operation_id,
    )

    with pytest.raises(sqlite3.IntegrityError):
        recoveries.save(second)


def test_store_id_must_reference_existing_store(tmp_path):
    _, recoveries = create_repositories(tmp_path / "recovery.db")

    with pytest.raises(sqlite3.IntegrityError):
        recoveries.save(create_request(uuid4()))


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "recovery.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    recoveries = SQLiteCredentialRecoveryRepository(database_path, unit_of_work)
    store = Store.create()
    request = create_request(store.id)

    with unit_of_work.transaction():
        stores.save(store)
        recoveries.save(request)
        assert recoveries.get_by_operation_id(request.operation_id) == request

    assert recoveries.get_by_operation_id(request.operation_id) == request


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "recovery.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    recoveries = SQLiteCredentialRecoveryRepository(database_path, unit_of_work)
    store = Store.create()
    request = create_request(store.id)

    with pytest.raises(ValueError), unit_of_work.transaction():
        stores.save(store)
        recoveries.save(request)
        raise ValueError("Test rollback")

    assert recoveries.get_by_operation_id(request.operation_id) is None
    assert stores.get_by_id(store.id) is None


def test_migrates_legacy_not_null_new_key_hash_schema(tmp_path):
    database_path = tmp_path / "legacy_recovery.db"
    stores = SQLiteStoreRepository(database_path)
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("""
            CREATE TABLE credential_recovery_requests (
                id TEXT PRIMARY KEY,
                operation_id TEXT NOT NULL UNIQUE,
                store_id TEXT NOT NULL,
                new_key_hash TEXT NOT NULL,
                challenge_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0
                    CHECK (failed_attempts >= 0),
                status TEXT NOT NULL
                    CHECK (status IN (
                        'pending', 'completed', 'expired', 'locked'
                    )),
                completed_at TEXT,
                FOREIGN KEY (store_id) REFERENCES stores(id)
            )
        """)
        connection.execute("""
            CREATE UNIQUE INDEX idx_credential_recovery_one_pending_per_store
            ON credential_recovery_requests(store_id)
            WHERE status = 'pending'
        """)
        connection.execute(
            """
            INSERT INTO credential_recovery_requests (
                id, operation_id, store_id, new_key_hash,
                challenge_hash, expires_at, created_at,
                failed_attempts, status, completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(request.id),
                str(request.operation_id),
                str(request.store_id),
                "legacy-hash",
                request.challenge_hash,
                request.expires_at.isoformat(),
                request.created_at.isoformat(),
                request.failed_attempts,
                request.status.value,
                None,
            ),
        )

    recoveries = SQLiteCredentialRecoveryRepository(database_path)

    assert recoveries.get_by_operation_id(request.operation_id) == request

    with closing(sqlite3.connect(database_path)) as connection, connection:
        columns = connection.execute(
            "PRAGMA table_info(credential_recovery_requests)"
        ).fetchall()
        new_key_hash = next(column for column in columns if column[1] == "new_key_hash")
        indexes = connection.execute(
            "PRAGMA index_list(credential_recovery_requests)"
        ).fetchall()

    assert new_key_hash[3] == 0
    assert any(
        index[1] == "idx_credential_recovery_one_pending_per_store" for index in indexes
    )


def test_existing_nullable_new_key_hash_schema_needs_no_migration(tmp_path):
    database_path = tmp_path / "recovery.db"

    SQLiteCredentialRecoveryRepository(database_path)
    repository = SQLiteCredentialRecoveryRepository(database_path)

    assert repository.database_path == str(database_path)


def test_existing_recovery_table_without_new_key_hash_is_rejected(tmp_path):
    from contextlib import closing

    database_path = tmp_path / "invalid_recovery.db"

    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute("""
            CREATE TABLE credential_recovery_requests (
                id TEXT PRIMARY KEY,
                operation_id TEXT NOT NULL UNIQUE,
                store_id TEXT NOT NULL,
                challenge_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                completed_at TEXT
            )
        """)

    with pytest.raises(
        RuntimeError,
        match="Recovery table has no new_key_hash column",
    ):
        SQLiteCredentialRecoveryRepository(database_path)


def test_create_table_rejects_unsupported_table_name(tmp_path):
    from contextlib import closing

    with (
        closing(sqlite3.connect(tmp_path / "recovery.db")) as connection,
        pytest.raises(
            ValueError,
            match="Unsupported recovery table name",
        ),
    ):
        SQLiteCredentialRecoveryRepository._create_table(
            connection,
            "unsupported_table",
        )
