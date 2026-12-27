from datetime import UTC, datetime
from pathlib import Path

import pytest

from application.create_store_registration_request_use_case import (
    CreateStoreRegistrationRequestUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.store_registration_request import StoreRegistrationRequest
from infrastructure.hmac_confirmation_challenge_provider import (
    HmacConfirmationChallengeProvider,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_registration_request_repository import (
    SQLiteStoreRegistrationRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


class FakeEmailPayloadCipher:
    def encrypt(self, plaintext: bytes) -> str:
        return "encrypted:" + plaintext.decode("utf-8")

    def decrypt(self, ciphertext: str) -> bytes:
        return ciphertext.removeprefix("encrypted:").encode("utf-8")


class FailingSQLiteEmailOutboxRepository(SQLiteEmailOutboxRepository):
    def save(self, message: EmailOutboxMessage) -> None:
        super().save(message)
        raise RuntimeError("Simulated outbox failure")


def create_sqlite_use_case(
    database_path: Path,
    *,
    fail_outbox: bool = False,
):
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    unit_of_work = SQLiteUnitOfWork(database_path)

    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    registration_repository = SQLiteStoreRegistrationRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    outbox_repository_class = (
        FailingSQLiteEmailOutboxRepository
        if fail_outbox
        else SQLiteEmailOutboxRepository
    )
    email_outbox_repository = outbox_repository_class(
        database_path,
        unit_of_work=unit_of_work,
    )

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        email_outbox_repository=email_outbox_repository,
        email_payload_cipher=FakeEmailPayloadCipher(),
        unit_of_work=unit_of_work,
        challenge_provider=HmacConfirmationChallengeProvider(
            "test-registration-code-pepper-32-bytes"
        ),
        clock=lambda: now,
    )

    return (
        use_case,
        registration_repository,
        email_outbox_repository,
        unit_of_work,
        now,
    )


def test_registration_request_and_email_are_saved_atomically(
    tmp_path: Path,
):
    database_path = tmp_path / "registration.db"
    (
        use_case,
        registration_repository,
        email_outbox_repository,
        unit_of_work,
        now,
    ) = create_sqlite_use_case(database_path)

    result = use_case.execute(
        name="Integration Store",
        email=" STORE@EXAMPLE.COM ",
        phone="+123456789",
    )

    assert result is not None

    saved_request = registration_repository.get_by_id(result.request.id)
    saved_messages = email_outbox_repository.get_due(now, 10)

    assert saved_request == result.request
    assert len(saved_messages) == 1
    assert saved_messages[0].recipient_email == "store@example.com"
    assert saved_messages[0].created_at == now
    assert unit_of_work.connection is None


def test_registration_request_and_email_are_rolled_back_together(
    tmp_path: Path,
):
    database_path = tmp_path / "registration_rollback.db"
    (
        use_case,
        registration_repository,
        email_outbox_repository,
        unit_of_work,
        now,
    ) = create_sqlite_use_case(
        database_path,
        fail_outbox=True,
    )

    with pytest.raises(RuntimeError, match="Simulated outbox failure"):
        use_case.execute(
            name="Integration Store",
            email="store@example.com",
        )

    assert registration_repository.get_pending_by_email("store@example.com") is None
    assert email_outbox_repository.get_due(now, 10) == []
    assert unit_of_work.connection is None


def test_expired_request_update_is_rolled_back_when_outbox_save_fails(
    tmp_path: Path,
):
    database_path = tmp_path / "expired_registration_rollback.db"
    (
        use_case,
        registration_repository,
        email_outbox_repository,
        unit_of_work,
        now,
    ) = create_sqlite_use_case(
        database_path,
        fail_outbox=True,
    )

    expired_request = StoreRegistrationRequest.create(
        name="Expired Store",
        email="store@example.com",
        token_hash="old-token-hash",
        token_expires_at=now.replace(hour=8),
        expires_at=now.replace(hour=9),
    )
    registration_repository.save(expired_request)

    with pytest.raises(RuntimeError, match="Simulated outbox failure"):
        use_case.execute(
            name="Replacement Store",
            email="store@example.com",
        )

    restored_request = registration_repository.get_by_id(expired_request.id)

    assert restored_request is not None
    assert restored_request.status.value == "pending"
    assert (
        registration_repository.get_pending_by_email("store@example.com")
        == restored_request
    )
    assert email_outbox_repository.get_due(now, 10) == []
    assert unit_of_work.connection is None
