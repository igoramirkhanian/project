import json
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from application.resend_store_registration_confirmation_use_case import (
    ResendStoreRegistrationConfirmationUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.store_registration_request import StoreRegistrationRequest
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)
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


class FixedChallengeProvider:
    def __init__(self):
        self.provider = HmacConfirmationChallengeProvider(
            "test-registration-code-pepper-32-bytes"
        )

    def generate(self) -> str:
        return "654321"

    def digest(self, value: str) -> str:
        return self.provider.digest(value)


class FailingEmailOutboxRepository(SQLiteEmailOutboxRepository):
    def save(self, message: EmailOutboxMessage) -> None:
        raise RuntimeError("Outbox save failed")


def create_test_environment(tmp_path, failing_outbox=False):
    database_path = tmp_path / "registration.db"

    unit_of_work = SQLiteUnitOfWork(database_path)

    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    registration_repository = SQLiteStoreRegistrationRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    sqlite_outbox_repository = SQLiteEmailOutboxRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    outbox_repository = (
        FailingEmailOutboxRepository(
            database_path,
            unit_of_work=unit_of_work,
        )
        if failing_outbox
        else sqlite_outbox_repository
    )

    cipher = FernetEmailPayloadCipher(Fernet.generate_key().decode("ascii"))

    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    challenge_provider = FixedChallengeProvider()

    request = StoreRegistrationRequest.create(
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
        token_hash=challenge_provider.digest("old-code"),
        token_expires_at=now - timedelta(minutes=5),
        expires_at=now + timedelta(hours=12),
    )

    registration_repository.save(request)

    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        email_outbox_repository=outbox_repository,
        email_payload_cipher=cipher,
        unit_of_work=unit_of_work,
        challenge_provider=challenge_provider,
        clock=lambda: now,
    )

    return (
        use_case,
        registration_repository,
        sqlite_outbox_repository,
        cipher,
        request,
        challenge_provider,
    )


def test_resend_confirmation_commits_code_and_outbox_together(tmp_path):
    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
        original_request,
        challenge_provider,
    ) = create_test_environment(tmp_path)

    result = use_case.execute(" STORE@EXAMPLE.COM ")

    assert result is True

    updated_request = registration_repository.get_by_id(original_request.id)
    messages = outbox_repository.get_due(
        datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
        10,
    )

    assert updated_request is not None
    assert updated_request.token_hash == challenge_provider.digest("654321")
    assert updated_request.token_hash != "654321"
    assert updated_request.token_hash != original_request.token_hash

    assert len(messages) == 1
    assert messages[0].recipient_email == "store@example.com"

    payload = json.loads(cipher.decrypt(messages[0].encrypted_payload).decode("utf-8"))

    assert payload["to"] == "store@example.com"
    assert "654321" in payload["text"]
    assert "confirmation_url" not in payload


def test_resend_confirmation_rolls_back_code_when_outbox_save_fails(
    tmp_path,
):
    (
        use_case,
        registration_repository,
        outbox_repository,
        _,
        original_request,
        _,
    ) = create_test_environment(
        tmp_path,
        failing_outbox=True,
    )

    with pytest.raises(RuntimeError, match="Outbox save failed"):
        use_case.execute("store@example.com")

    request_after_failure = registration_repository.get_by_id(original_request.id)

    assert request_after_failure == original_request
    assert outbox_repository.get_latest_created_at("store@example.com") is None
    assert (
        outbox_repository.count_created_since(
            "store@example.com",
            datetime(2026, 12, 15, 11, 0, tzinfo=UTC),
        )
        == 0
    )
