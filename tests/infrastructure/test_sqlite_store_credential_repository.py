import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from domain.store import Store
from domain.store_credential import StoreCredential
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def create_repositories(database_path):
    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)
    return store_repository, credential_repository


def test_save_and_get_by_id(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    credential = StoreCredential.create(store.id, "hash-123")
    credentials.save(credential)

    assert credentials.get_by_id(credential.id) == credential


def test_get_by_id_returns_none_for_unknown_credential(tmp_path):
    _, credentials = create_repositories(tmp_path / "credentials.db")

    assert credentials.get_by_id(uuid4()) is None


def test_get_by_key_hash_returns_credential(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    credential = StoreCredential.create(store.id, "hash-123")
    credentials.save(credential)

    assert credentials.get_by_key_hash("hash-123") == credential


def test_get_by_key_hash_returns_none_for_unknown_hash(tmp_path):
    _, credentials = create_repositories(tmp_path / "credentials.db")

    assert credentials.get_by_key_hash("unknown") is None


def test_get_by_store_id_returns_only_store_credentials(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    first_store = Store.create()
    second_store = Store.create()
    stores.save(first_store)
    stores.save(second_store)

    first = StoreCredential.create(first_store.id, "hash-1")
    second = StoreCredential.create(first_store.id, "hash-2")
    other = StoreCredential.create(second_store.id, "hash-3")

    credentials.save(first)
    credentials.save(second)
    credentials.save(other)

    assert credentials.get_by_store_id(first_store.id) == [first, second]


def test_get_by_store_id_returns_empty_list_for_unknown_store(tmp_path):
    _, credentials = create_repositories(tmp_path / "credentials.db")

    assert credentials.get_by_store_id(uuid4()) == []


def test_update_revokes_credential(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    credential = StoreCredential.create(store.id, "hash-123")
    credentials.save(credential)

    revoked_at = datetime.now(UTC)
    revoked = replace(credential, revoked_at=revoked_at)
    credentials.update(revoked)

    restored = credentials.get_by_id(credential.id)
    assert restored == revoked
    assert restored is not None
    assert restored.is_active is False


def test_key_hash_must_be_unique(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    credentials.save(StoreCredential.create(store.id, "same-hash"))

    with pytest.raises(sqlite3.IntegrityError):
        credentials.save(StoreCredential.create(store.id, "same-hash"))


def test_store_id_must_reference_existing_store(tmp_path):
    _, credentials = create_repositories(tmp_path / "credentials.db")
    credential = StoreCredential.create(uuid4(), "hash-123")

    with pytest.raises(sqlite3.IntegrityError):
        credentials.save(credential)


def test_created_at_preserves_utc_timezone(tmp_path):
    database_path = tmp_path / "credentials.db"
    stores, credentials = create_repositories(database_path)
    store = Store.create()
    stores.save(store)

    credential = StoreCredential.create(store.id, "hash-123")
    credentials.save(credential)

    restored = credentials.get_by_id(credential.id)

    assert restored is not None
    assert restored.created_at == credential.created_at
    assert restored.created_at.tzinfo == UTC


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

    database_path = tmp_path / "credentials.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    credentials = SQLiteStoreCredentialRepository(database_path, unit_of_work)
    store = Store.create()
    credential = StoreCredential.create(store.id, "hash-123")

    with unit_of_work.transaction():
        stores.save(store)
        credentials.save(credential)
        assert credentials.get_by_id(credential.id) == credential

    assert credentials.get_by_id(credential.id) == credential


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

    database_path = tmp_path / "credentials.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    stores = SQLiteStoreRepository(database_path, unit_of_work)
    credentials = SQLiteStoreCredentialRepository(database_path, unit_of_work)
    store = Store.create()
    credential = StoreCredential.create(store.id, "hash-123")

    with pytest.raises(ValueError), unit_of_work.transaction():
        stores.save(store)
        credentials.save(credential)
        raise ValueError("Test error")

    assert credentials.get_by_id(credential.id) is None
    assert stores.get_by_id(store.id) is None
