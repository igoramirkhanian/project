import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from application.confirm_store_registration_use_case import (
    ConfirmStoreRegistrationUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from domain.registration_status import RegistrationStatus
from domain.store_registration_request import StoreRegistrationRequest
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_registration_request_repository import (
    SQLiteStoreRegistrationRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


class FailingSQLiteStoreRegistrationRequestRepository(
    SQLiteStoreRegistrationRequestRepository
):
    def update(self, request):
        super().update(request)
        raise RuntimeError("Simulated registration update failure")


def create_sqlite_use_case(
    database_path: Path,
    *,
    fail_registration_update: bool = False,
):
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    token = "integration-confirmation-token"

    unit_of_work = SQLiteUnitOfWork(database_path)

    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    registration_repository_class = (
        FailingSQLiteStoreRegistrationRequestRepository
        if fail_registration_update
        else SQLiteStoreRegistrationRequestRepository
    )
    registration_repository = registration_repository_class(
        database_path,
        unit_of_work=unit_of_work,
    )

    credential_repository = SQLiteStoreCredentialRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    request = replace(
        StoreRegistrationRequest.create(
            name="Integration Store",
            email="store@example.com",
            phone="+123456789",
            token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
            token_expires_at=now + timedelta(minutes=30),
            expires_at=now + timedelta(hours=24),
        ),
        created_at=now,
    )
    registration_repository.save(request)

    credential_use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    use_case = ConfirmStoreRegistrationUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        credential_use_case=credential_use_case,
        unit_of_work=unit_of_work,
        clock=lambda: now,
    )

    return (
        use_case,
        request,
        registration_repository,
        store_repository,
        credential_repository,
        unit_of_work,
        token,
    )


def test_store_registration_confirmation_is_saved_atomically(
    tmp_path: Path,
    monkeypatch,
):
    database_path = tmp_path / "confirmation.db"

    (
        use_case,
        request,
        registration_repository,
        store_repository,
        credential_repository,
        unit_of_work,
        token,
    ) = create_sqlite_use_case(database_path)

    monkeypatch.setattr(
        "application.create_store_credential_use_case.secrets.token_urlsafe",
        lambda _length: "integration-store-secret",
    )

    result = use_case.execute(token)

    saved_request = registration_repository.get_by_id(request.id)
    saved_store = store_repository.get_by_id(result.store.id)
    saved_credentials = credential_repository.get_by_store_id(result.store.id)

    assert saved_request == result.request
    assert saved_request is not None
    assert saved_request.status == RegistrationStatus.VERIFIED
    assert saved_request.store_id == result.store.id

    assert saved_store == result.store
    assert len(saved_credentials) == 1
    assert (
        saved_credentials[0].key_hash
        == hashlib.sha256(b"integration-store-secret").hexdigest()
    )

    assert unit_of_work.connection is None


def test_store_registration_confirmation_rolls_back_all_changes(
    tmp_path: Path,
    monkeypatch,
):
    database_path = tmp_path / "confirmation_rollback.db"

    (
        use_case,
        request,
        registration_repository,
        store_repository,
        credential_repository,
        unit_of_work,
        token,
    ) = create_sqlite_use_case(
        database_path,
        fail_registration_update=True,
    )

    monkeypatch.setattr(
        "application.create_store_credential_use_case.secrets.token_urlsafe",
        lambda _length: "integration-store-secret",
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated registration update failure",
    ):
        use_case.execute(token)

    saved_request = registration_repository.get_by_id(request.id)

    assert saved_request == request
    assert saved_request is not None
    assert saved_request.status == RegistrationStatus.PENDING
    assert saved_request.store_id is None

    assert store_repository.get_by_email("store@example.com") is None
    assert credential_repository.get_by_store_id(request.id) == []

    assert unit_of_work.connection is None
