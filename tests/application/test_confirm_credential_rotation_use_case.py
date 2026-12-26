from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from application.confirm_credential_rotation_use_case import (
    ConfirmCredentialRotationUseCase,
)
from domain.credential_rotation_request import CredentialRotationRequest
from domain.credential_rotation_status import CredentialRotationStatus
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus
from infrastructure.sqlite_credential_rotation_repository import (
    SQLiteCredentialRotationRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)


class ChallengeProvider:
    def digest(self, value):
        return f"hash:{value}"

    def generate(self):
        return "123456"


class FailingRotationRepository:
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
    database_path = tmp_path / "rotation-confirmation.db"
    unit_of_work = SQLiteUnitOfWork(database_path)

    stores = SQLiteStoreRepository(database_path, unit_of_work)
    credentials = SQLiteStoreCredentialRepository(
        database_path,
        unit_of_work,
    )
    rotations = SQLiteCredentialRotationRepository(
        database_path,
        unit_of_work,
    )

    store = replace(
        Store.create(name="Asamba", email="owner@example.com"),
        status=StoreStatus.ACTIVE,
    )
    old_credential = StoreCredential.create(store.id, "old-key-hash")
    request = CredentialRotationRequest.create(
        operation_id=uuid4(),
        store_id=store.id,
        new_key_hash="new-key-hash",
        challenge_hash="hash:123456",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=30),
    )

    with unit_of_work.transaction():
        stores.save(store)
        credentials.save(old_credential)
        rotations.save(request)

    rotation_repository = FailingRotationRepository(rotations) if failing else rotations

    use_case = ConfirmCredentialRotationUseCase(
        rotation_repository=rotation_repository,
        store_repository=stores,
        credential_repository=credentials,
        unit_of_work=unit_of_work,
        challenge_provider=ChallengeProvider(),
        clock=lambda: request.expires_at if expired else NOW,
    )

    return use_case, stores, credentials, rotations, store, old_credential, request


def test_successfully_replaces_old_credential(tmp_path):
    use_case, _, credentials, rotations, store, old, request = setup_case(tmp_path)

    new = use_case.execute(request.operation_id, "123456")

    assert new.store_id == store.id
    assert new.key_hash == "new-key-hash"
    assert new.is_active

    restored_old = credentials.get_by_id(old.id)
    assert restored_old is not None
    assert not restored_old.is_active

    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert active == [new]

    restored_request = rotations.get_by_operation_id(request.operation_id)
    assert restored_request is not None
    assert restored_request.status == CredentialRotationStatus.COMPLETED


def test_repeated_confirmation_returns_same_new_credential(tmp_path):
    use_case, _, credentials, _, store, _, request = setup_case(tmp_path)

    first = use_case.execute(request.operation_id, "123456")
    second = use_case.execute(request.operation_id, "123456")

    assert second == first
    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert active == [first]


def test_wrong_code_does_not_change_credentials(tmp_path):
    use_case, _, credentials, rotations, store, old, request = setup_case(tmp_path)

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "000000")

    assert credentials.get_by_id(old.id) == old
    assert len(credentials.get_by_store_id(store.id)) == 1

    updated = rotations.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 1
    assert updated.status == CredentialRotationStatus.PENDING


def test_fifth_wrong_attempt_locks_request(tmp_path):
    use_case, _, _, rotations, _, _, request = setup_case(tmp_path)

    for _ in range(5):
        with pytest.raises(ValueError):
            use_case.execute(request.operation_id, "000000")

    updated = rotations.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 5
    assert updated.status == CredentialRotationStatus.LOCKED


def test_expired_request_is_marked_expired(tmp_path):
    use_case, _, credentials, rotations, store, old, request = setup_case(
        tmp_path,
        expired=True,
    )

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "123456")

    updated_request = rotations.get_by_operation_id(request.operation_id)
    assert updated_request is not None
    assert updated_request.status == CredentialRotationStatus.EXPIRED
    assert credentials.get_by_id(old.id) == old
    assert credentials.get_by_store_id(store.id) == [old]


def test_failure_rolls_back_entire_key_replacement(tmp_path):
    (
        use_case,
        _,
        credentials,
        rotations,
        store,
        old,
        request,
    ) = setup_case(tmp_path, failing=True)

    with pytest.raises(RuntimeError, match="Simulated failure"):
        use_case.execute(request.operation_id, "123456")

    assert credentials.get_by_id(old.id) == old
    assert credentials.get_by_key_hash("new-key-hash") is None
    assert len(credentials.get_by_store_id(store.id)) == 1

    restored_request = rotations.get_by_operation_id(request.operation_id)
    assert restored_request == request


def test_rotation_status_returns_pending_and_completed(tmp_path):
    from application.get_credential_rotation_status_use_case import (
        GetCredentialRotationStatusUseCase,
    )

    (
        confirm_use_case,
        _,
        credentials,
        rotations,
        _,
        _,
        request,
    ) = setup_case(tmp_path)

    status_use_case = GetCredentialRotationStatusUseCase(
        rotation_repository=rotations,
        credential_repository=credentials,
    )

    pending = status_use_case.execute(
        request.operation_id,
        request.new_key_hash,
    )
    assert pending.status == "pending"
    assert pending.credential is None

    missing = status_use_case.execute(
        request.operation_id,
        "different-key-hash",
    )
    assert missing.status == "not_found"

    confirm_use_case.execute(request.operation_id, "123456")

    completed = status_use_case.execute(
        request.operation_id,
        request.new_key_hash,
    )
    assert completed.status == "completed"
    assert completed.credential is not None
    assert completed.credential.key_hash == request.new_key_hash
    assert completed.credential.is_active


def test_rotation_status_returns_locked_request(tmp_path):
    from application.get_credential_rotation_status_use_case import (
        GetCredentialRotationStatusUseCase,
    )

    (
        confirm_use_case,
        _,
        credentials,
        rotations,
        _,
        _,
        request,
    ) = setup_case(tmp_path)

    for _ in range(5):
        with pytest.raises(ValueError):
            confirm_use_case.execute(request.operation_id, "000000")

    status_use_case = GetCredentialRotationStatusUseCase(
        rotation_repository=rotations,
        credential_repository=credentials,
    )

    result = status_use_case.execute(
        request.operation_id,
        request.new_key_hash,
    )

    assert result.status == "locked"
    assert result.credential is None


def test_repeated_confirmation_with_wrong_code_is_rejected(tmp_path):
    use_case, _, credentials, rotations, store, old, request = setup_case(tmp_path)

    new = use_case.execute(request.operation_id, "123456")

    with pytest.raises(ValueError):
        use_case.execute(request.operation_id, "000000")

    restored_old = credentials.get_by_id(old.id)
    assert restored_old is not None
    assert not restored_old.is_active
    assert credentials.get_by_id(new.id) == new

    active = [item for item in credentials.get_by_store_id(store.id) if item.is_active]
    assert active == [new]

    completed_request = rotations.get_by_operation_id(request.operation_id)
    assert completed_request is not None
    assert completed_request.status == CredentialRotationStatus.COMPLETED


def test_blank_code_is_rejected(tmp_path):
    use_case, _, _, _, _, _, request = setup_case(tmp_path)

    with pytest.raises(ValueError, match="Invalid confirmation code"):
        use_case.execute(request.operation_id, "  ")


def test_confirmation_is_rejected_when_request_does_not_exist(
    tmp_path,
    monkeypatch,
):
    use_case, _, _, _, _, _, request = setup_case(tmp_path)

    monkeypatch.setattr(
        use_case.rotation_repository,
        "get_by_operation_id",
        lambda operation_id: None,
    )

    with pytest.raises(ValueError, match="Invalid or expired confirmation code"):
        use_case.execute(request.operation_id, "123456")


def test_repeated_confirmation_is_rejected_when_new_credential_is_missing(
    tmp_path,
    monkeypatch,
):
    use_case, _, _, _, _, _, request = setup_case(tmp_path)

    use_case.execute(request.operation_id, "123456")

    monkeypatch.setattr(
        use_case.credential_repository,
        "get_by_key_hash",
        lambda key_hash: None,
    )

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation code",
    ):
        use_case.execute(request.operation_id, "123456")


def test_locked_request_rejects_correct_confirmation_code(tmp_path):
    use_case, _, _, rotations, _, _, request = setup_case(tmp_path)

    for _ in range(5):
        with pytest.raises(ValueError):
            use_case.execute(request.operation_id, "000000")

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation code",
    ):
        use_case.execute(request.operation_id, "123456")

    locked_request = rotations.get_by_operation_id(request.operation_id)
    assert locked_request is not None
    assert locked_request.status == CredentialRotationStatus.LOCKED


def test_rotation_is_rejected_when_store_does_not_exist(tmp_path, monkeypatch):
    use_case, _, credentials, rotations, _, old_credential, request = setup_case(
        tmp_path
    )

    monkeypatch.setattr(
        use_case.store_repository,
        "get_by_id",
        lambda store_id: None,
    )

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation code",
    ):
        use_case.execute(request.operation_id, "123456")

    assert credentials.get_by_key_hash(old_credential.key_hash) is not None
    pending_request = rotations.get_by_operation_id(request.operation_id)
    assert pending_request is not None
    assert pending_request.status == CredentialRotationStatus.PENDING


def test_rotation_status_returns_not_found_for_inactive_credential(
    tmp_path,
    monkeypatch,
):
    from application.get_credential_rotation_status_use_case import (
        GetCredentialRotationStatusUseCase,
    )

    (
        confirm_use_case,
        _,
        credentials,
        rotations,
        _,
        _,
        request,
    ) = setup_case(tmp_path)

    credential = confirm_use_case.execute(
        request.operation_id,
        "123456",
    )

    monkeypatch.setattr(
        credentials,
        "get_by_key_hash",
        lambda key_hash: replace(credential, revoked_at=NOW),
    )

    status_use_case = GetCredentialRotationStatusUseCase(
        rotation_repository=rotations,
        credential_repository=credentials,
    )

    result = status_use_case.execute(
        request.operation_id,
        request.new_key_hash,
    )

    assert result.status == "not_found"
    assert result.credential is None
