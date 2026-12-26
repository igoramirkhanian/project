import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from application.confirm_credential_recovery_use_case import (
    ConfirmCredentialRecoveryUseCase,
)
from application.get_credential_recovery_status_use_case import (
    GetCredentialRecoveryStatusUseCase,
)
from domain.credential_recovery_request import CredentialRecoveryRequest
from domain.credential_recovery_status import CredentialRecoveryStatus
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus
from infrastructure.sqlite_credential_recovery_repository import (
    SQLiteCredentialRecoveryRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
NEW_SECRET = "server-generated-api-key"
NEW_KEY_HASH = hashlib.sha256(NEW_SECRET.encode()).hexdigest()


class ChallengeProvider:
    def digest(self, value):
        return f"hash:{value}"

    def generate(self):
        return "123456"


class FailingRecoveryRepository:
    def __init__(self, repository):
        self.repository = repository

    def save(self, request):
        self.repository.save(request)

    def get_by_operation_id(self, operation_id):
        return self.repository.get_by_operation_id(operation_id)

    def get_pending_by_store_id(self, store_id):
        return self.repository.get_pending_by_store_id(store_id)

    def update(self, request):
        self.repository.update(request)
        raise RuntimeError("Simulated failure")


def setup_case(tmp_path, failing=False, expired=False):
    database_path = tmp_path / "recovery-confirmation.db"
    unit_of_work = SQLiteUnitOfWork(database_path)

    stores = SQLiteStoreRepository(database_path, unit_of_work)
    credentials = SQLiteStoreCredentialRepository(
        database_path,
        unit_of_work,
    )
    recoveries = SQLiteCredentialRecoveryRepository(
        database_path,
        unit_of_work,
    )

    store = replace(
        Store.create(name="Asamba", email="owner@example.com"),
        status=StoreStatus.ACTIVE,
    )
    old_credential = StoreCredential.create(store.id, "old-key-hash")
    request = CredentialRecoveryRequest.create(
        operation_id=uuid4(),
        store_id=store.id,
        challenge_hash="hash:123456",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=30),
    )

    with unit_of_work.transaction():
        stores.save(store)
        credentials.save(old_credential)
        recoveries.save(request)

    recovery_repository = (
        FailingRecoveryRepository(recoveries) if failing else recoveries
    )

    use_case = ConfirmCredentialRecoveryUseCase(
        recovery_repository=recovery_repository,
        store_repository=stores,
        credential_repository=credentials,
        unit_of_work=unit_of_work,
        challenge_provider=ChallengeProvider(),
        clock=lambda: request.expires_at if expired else NOW,
        key_generator=lambda: NEW_SECRET,
    )

    return (
        use_case,
        credentials,
        recoveries,
        store,
        old_credential,
        request,
    )


def test_successfully_recovers_store_access(tmp_path):
    use_case, credentials, recoveries, store, old, request = setup_case(tmp_path)

    result = use_case.execute(request.operation_id, "123456")

    assert result.store_id == store.id
    assert result.secret_key == NEW_SECRET
    assert result.credential_id is not None
    assert result.created_at is not None

    new = credentials.get_by_id(result.credential_id)
    assert new is not None
    assert new.key_hash == NEW_KEY_HASH
    assert new.is_active

    restored_old = credentials.get_by_id(old.id)
    assert restored_old is not None
    assert not restored_old.is_active

    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert active == [new]

    restored_request = recoveries.get_by_operation_id(request.operation_id)
    assert restored_request is not None
    assert restored_request.status == CredentialRecoveryStatus.COMPLETED


def test_repeated_confirmation_does_not_return_secret_again(tmp_path):
    use_case, credentials, _, store, _, request = setup_case(tmp_path)

    first = use_case.execute(request.operation_id, "123456")

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "123456")

    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert len(active) == 1
    assert active[0].id == first.credential_id


def test_wrong_code_does_not_change_credentials(tmp_path):
    use_case, credentials, recoveries, store, old, request = setup_case(tmp_path)

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "000000")

    assert credentials.get_by_id(old.id) == old
    assert len(credentials.get_by_store_id(store.id)) == 1

    updated = recoveries.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 1
    assert updated.status == CredentialRecoveryStatus.PENDING


def test_fifth_wrong_attempt_locks_request(tmp_path):
    use_case, _, recoveries, _, _, request = setup_case(tmp_path)

    for _ in range(5):
        with pytest.raises(ValueError):
            use_case.execute(request.operation_id, "000000")

    updated = recoveries.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 5
    assert updated.status == CredentialRecoveryStatus.LOCKED


def test_expired_request_is_marked_expired(tmp_path):
    use_case, credentials, recoveries, store, old, request = setup_case(
        tmp_path,
        expired=True,
    )

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "123456")

    updated = recoveries.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.status == CredentialRecoveryStatus.EXPIRED
    assert credentials.get_by_id(old.id) == old
    assert credentials.get_by_store_id(store.id) == [old]


def test_failure_rolls_back_entire_key_replacement(tmp_path):
    (
        use_case,
        credentials,
        recoveries,
        store,
        old,
        request,
    ) = setup_case(tmp_path, failing=True)

    with pytest.raises(RuntimeError, match="Simulated failure"):
        use_case.execute(request.operation_id, "123456")

    assert credentials.get_by_id(old.id) == old
    assert credentials.get_by_key_hash(NEW_KEY_HASH) is None
    assert len(credentials.get_by_store_id(store.id)) == 1

    restored_request = recoveries.get_by_operation_id(request.operation_id)
    assert restored_request == request


def test_repeated_confirmation_with_wrong_code_is_rejected(tmp_path):
    use_case, credentials, recoveries, store, old, request = setup_case(tmp_path)

    result = use_case.execute(request.operation_id, "123456")

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "000000")

    restored_old = credentials.get_by_id(old.id)
    assert restored_old is not None
    assert not restored_old.is_active

    new = credentials.get_by_id(result.credential_id)
    assert new is not None
    assert new.is_active

    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert active == [new]

    completed_request = recoveries.get_by_operation_id(request.operation_id)
    assert completed_request is not None
    assert completed_request.status == CredentialRecoveryStatus.COMPLETED


def test_blank_code_is_rejected(tmp_path):
    use_case, _, _, _, _, request = setup_case(tmp_path)

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "  ")


def test_recovery_status_returns_pending_and_not_found(tmp_path):
    _, _, recoveries, _, _, request = setup_case(tmp_path)

    status_use_case = GetCredentialRecoveryStatusUseCase(
        recovery_repository=recoveries,
    )

    pending = status_use_case.execute(request.operation_id)
    assert pending.status == "pending"
    assert not hasattr(pending, "credential")

    missing = status_use_case.execute(uuid4())
    assert missing.status == "not_found"
    assert not hasattr(missing, "credential")


def test_recovery_status_returns_completed_without_credential_data(tmp_path):
    confirm_use_case, _, recoveries, _, _, request = setup_case(tmp_path)

    confirm_use_case.execute(request.operation_id, "123456")

    status_use_case = GetCredentialRecoveryStatusUseCase(
        recovery_repository=recoveries,
    )
    result = status_use_case.execute(request.operation_id)

    assert result.status == "completed"
    assert not hasattr(result, "credential")


def test_recovery_status_returns_locked_request(tmp_path):
    confirm_use_case, _, recoveries, _, _, request = setup_case(tmp_path)

    for _ in range(5):
        with pytest.raises(ValueError):
            confirm_use_case.execute(request.operation_id, "000000")

    status_use_case = GetCredentialRecoveryStatusUseCase(
        recovery_repository=recoveries,
    )
    result = status_use_case.execute(request.operation_id)

    assert result.status == "locked"
    assert not hasattr(result, "credential")


def test_recovery_is_rejected_when_store_does_not_exist(
    tmp_path,
    monkeypatch,
):
    use_case, credentials, recoveries, _, old, request = setup_case(tmp_path)

    monkeypatch.setattr(
        use_case.store_repository,
        "get_by_id",
        lambda store_id: None,
    )

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "123456")

    assert credentials.get_by_id(old.id) == old
    assert len(credentials.get_by_store_id(old.store_id)) == 1

    updated_request = recoveries.get_by_operation_id(request.operation_id)
    assert updated_request is not None
    assert updated_request.status == CredentialRecoveryStatus.PENDING
