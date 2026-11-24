import sqlite3
from dataclasses import replace
from datetime import UTC
from uuid import uuid4

import pytest

from domain.store import Store
from domain.store_status import StoreStatus
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def test_save_and_get_by_id(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    store = Store.create(
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
    )

    repository.save(store)

    assert repository.get_by_id(store.id) == store


def test_get_by_id_returns_none_for_unknown_store(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")

    assert repository.get_by_id(uuid4()) is None


def test_get_by_email_returns_store(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    store = Store.create(email="store@example.com")

    repository.save(store)

    assert repository.get_by_email("store@example.com") == store


def test_get_by_email_returns_none_for_unknown_email(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")

    assert repository.get_by_email("unknown@example.com") is None


def test_update_changes_store_data(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    store = Store.create(name="Old Name", email="old@example.com")
    repository.save(store)

    updated_store = replace(
        store,
        name="New Name",
        email="new@example.com",
        phone="+123456789",
        status=StoreStatus.ACTIVE,
    )

    repository.update(updated_store)

    assert repository.get_by_id(store.id) == updated_store
    assert repository.get_by_email("old@example.com") is None
    assert repository.get_by_email("new@example.com") == updated_store


def test_email_must_be_unique(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    first_store = Store.create(email="same@example.com")
    second_store = Store.create(email="same@example.com")

    repository.save(first_store)

    with pytest.raises(sqlite3.IntegrityError):
        repository.save(second_store)


def test_multiple_stores_can_have_empty_email(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    first_store = Store.create()
    second_store = Store.create()

    repository.save(first_store)
    repository.save(second_store)

    assert repository.get_by_id(first_store.id) == first_store
    assert repository.get_by_id(second_store.id) == second_store


def test_created_at_preserves_utc_timezone(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    store = Store.create()

    repository.save(store)
    restored_store = repository.get_by_id(store.id)

    assert restored_store is not None
    assert restored_store.created_at == store.created_at
    assert restored_store.created_at.tzinfo == UTC


def test_update_does_not_change_store_id(tmp_path):
    repository = SQLiteStoreRepository(tmp_path / "stores.db")
    store = Store.create(name="Example")
    repository.save(store)

    updated_store = replace(store, name="Updated")

    repository.update(updated_store)

    restored_store = repository.get_by_id(store.id)
    assert restored_store is not None
    assert restored_store.id == store.id


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

    database_path = tmp_path / "stores.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreRepository(database_path, unit_of_work)
    store = Store.create(name="Transactional Store")

    with unit_of_work.transaction():
        repository.save(store)
        assert repository.get_by_id(store.id) == store

    assert repository.get_by_id(store.id) == store


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

    database_path = tmp_path / "stores.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreRepository(database_path, unit_of_work)
    store = Store.create(name="Rollback Store")

    with pytest.raises(ValueError), unit_of_work.transaction():
        repository.save(store)
        raise ValueError("Test error")

    assert repository.get_by_id(store.id) is None
