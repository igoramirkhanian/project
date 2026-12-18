import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from domain.registration_status import RegistrationStatus
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest
from infrastructure.sqlite_store_registration_request_repository import (
    SQLiteStoreRegistrationRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_repository(database_path):
    SQLiteStoreRepository(database_path)
    return SQLiteStoreRegistrationRequestRepository(database_path)


def create_request(
    *,
    email: str = "owner@example.com",
    token_hash: str = "token-hash",
) -> StoreRegistrationRequest:
    now = datetime.now(UTC)

    return StoreRegistrationRequest.create(
        name="Test Store",
        email=email,
        phone="+123456789",
        token_hash=token_hash,
        token_expires_at=now + timedelta(minutes=30),
        expires_at=now + timedelta(hours=24),
    )


def test_save_and_get_by_id(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)
    request = create_request()

    repository.save(request)

    result = repository.get_by_id(request.id)
    assert result is not None

    assert result == request


def test_get_pending_by_email_returns_pending_request(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)
    request = create_request()

    repository.save(request)

    result = repository.get_pending_by_email("owner@example.com")

    assert result is not None
    assert result == request
    assert result.status == RegistrationStatus.PENDING


def test_get_pending_by_email_returns_none_for_unknown_email(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)

    result = repository.get_pending_by_email("unknown@example.com")

    assert result is None


def test_get_by_token_hash_returns_matching_request(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)
    request = create_request()

    repository.save(request)

    result = repository.get_by_token_hash("token-hash")

    assert result == request


def test_update_persists_failed_attempts(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)
    request = create_request()
    repository.save(request)

    updated_request = request.register_failed_attempt()
    repository.update(updated_request)

    result = repository.get_by_id(request.id)
    assert result is not None

    assert result == updated_request
    assert result.failed_attempts == 1


def test_update_persists_expired_status(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)
    request = create_request()
    repository.save(request)

    now = request.expires_at + timedelta(seconds=1)
    expired_request = request.mark_expired(now)
    repository.update(expired_request)

    result = repository.get_by_id(request.id)
    assert result is not None

    assert result == expired_request
    assert result.status == RegistrationStatus.EXPIRED
    assert repository.get_pending_by_email(request.email) is None


def test_duplicate_token_hash_is_rejected(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)

    repository.save(create_request(email="first@example.com"))

    with pytest.raises(sqlite3.IntegrityError):
        repository.save(create_request(email="second@example.com"))


def test_unit_of_work_commits_repository_changes(tmp_path):
    database_path = tmp_path / "test.db"
    SQLiteStoreRepository(database_path)
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreRegistrationRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    request = create_request()

    with unit_of_work.transaction():
        repository.save(request)

    assert repository.get_by_id(request.id) == request


def test_unit_of_work_rolls_back_repository_changes(tmp_path):
    database_path = tmp_path / "test.db"
    SQLiteStoreRepository(database_path)
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteStoreRegistrationRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    request = create_request()

    with (
        pytest.raises(RuntimeError, match="rollback test"),
        unit_of_work.transaction(),
    ):
        repository.save(request)
        raise RuntimeError("rollback test")

    assert repository.get_by_id(request.id) is None


def test_verified_request_persists_store_id(tmp_path):
    database_path = tmp_path / "test.db"
    store_repository = SQLiteStoreRepository(database_path)
    repository = SQLiteStoreRegistrationRequestRepository(database_path)

    store = Store.create(
        name="Verified Store",
        email="verified@example.com",
    )
    store_repository.save(store)

    request = create_request(email="verified@example.com")
    verified_request = request.mark_verified(
        store.id,
        datetime.now(UTC),
    )

    repository.save(verified_request)

    result = repository.get_by_id(request.id)
    assert result is not None

    assert result == verified_request
    assert result.status == RegistrationStatus.VERIFIED
    assert result.store_id == store.id


def test_save_rejects_nonexistent_store_id(tmp_path):
    database_path = tmp_path / "test.db"
    repository = create_repository(database_path)

    request = create_request()
    verified_request = request.mark_verified(
        Store.create().id,
        datetime.now(UTC),
    )

    with pytest.raises(sqlite3.IntegrityError):
        repository.save(verified_request)
