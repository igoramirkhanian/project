import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.credential_rotation_request import CredentialRotationRequest
from domain.store import Store
from infrastructure.sqlite_credential_rotation_repository import (
    SQLiteCredentialRotationRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_repositories(database_path):
    stores = SQLiteStoreRepository(database_path)
    rotations = SQLiteCredentialRotationRepository(database_path)
    return stores, rotations


def create_request(store_id):
    now = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    return CredentialRotationRequest.create(
        operation_id=uuid4(),
        store_id=store_id,
        new_key_hash="new-key-hash",
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_save_and_get_by_operation_id(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)

    rotations.save(request)

    assert rotations.get_by_operation_id(request.operation_id) == request


def test_get_by_operation_id_returns_none_for_unknown_operation(tmp_path):
    _, rotations = create_repositories(tmp_path / "rotation.db")

    assert rotations.get_by_operation_id(uuid4()) is None


def test_get_pending_by_store_id(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)
    rotations.save(request)

    assert rotations.get_pending_by_store_id(store.id) == request


def test_get_pending_returns_none_for_unknown_store(tmp_path):
    _, rotations = create_repositories(tmp_path / "rotation.db")

    assert rotations.get_pending_by_store_id(uuid4()) is None


def test_update_rotation_request(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)
    request = create_request(store.id)
    rotations.save(request)

    completed = request.mark_completed(request.created_at + timedelta(minutes=5))
    rotations.update(completed)

    assert rotations.get_by_operation_id(request.operation_id) == completed
    assert rotations.get_pending_by_store_id(store.id) is None


def test_only_one_pending_request_per_store(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)

    rotations.save(create_request(store.id))

    with pytest.raises(sqlite3.IntegrityError):
        rotations.save(create_request(store.id))


def test_new_pending_request_allowed_after_completion(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)
    first = create_request(store.id)
    rotations.save(first)

    rotations.update(first.mark_completed(first.created_at + timedelta(minutes=5)))
    second = create_request(store.id)
    rotations.save(second)

    assert rotations.get_pending_by_store_id(store.id) == second


def test_operation_id_must_be_unique(tmp_path):
    stores, rotations = create_repositories(tmp_path / "rotation.db")
    store = Store.create()
    stores.save(store)
    first = create_request(store.id)
    rotations.save(first)

    second = replace(
        create_request(store.id),
        operation_id=first.operation_id,
    )

    with pytest.raises(sqlite3.IntegrityError):
        rotations.save(second)


def test_store_id_must_reference_existing_store(tmp_path):
    _, rotations = create_repositories(tmp_path / "rotation.db")

    with pytest.raises(sqlite3.IntegrityError):
        rotations.save(create_request(uuid4()))


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "rotation.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    rotations = SQLiteCredentialRotationRepository(database_path, unit_of_work)
    store = Store.create()
    request = create_request(store.id)

    with unit_of_work.transaction():
        stores.save(store)
        rotations.save(request)
        assert rotations.get_by_operation_id(request.operation_id) == request

    assert rotations.get_by_operation_id(request.operation_id) == request


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "rotation.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    rotations = SQLiteCredentialRotationRepository(database_path, unit_of_work)
    store = Store.create()
    request = create_request(store.id)

    with pytest.raises(ValueError), unit_of_work.transaction():
        stores.save(store)
        rotations.save(request)
        raise ValueError("Test rollback")

    assert rotations.get_by_operation_id(request.operation_id) is None
    assert stores.get_by_id(store.id) is None
