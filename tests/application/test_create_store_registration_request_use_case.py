import hashlib
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from application.create_store_registration_request_use_case import (
    EMAIL_SUBJECT,
    CreateStoreRegistrationRequestUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest


class FakeRegistrationRepository:
    def __init__(self):
        self.requests: list[StoreRegistrationRequest] = []

    def save(self, request: StoreRegistrationRequest) -> None:
        self.requests.append(request)

    def get_by_id(self, request_id: UUID):
        return next(
            (item for item in self.requests if item.id == request_id),
            None,
        )

    def get_pending_by_email(self, email: str):
        return next(
            (
                item
                for item in self.requests
                if item.email == email and item.status.value == "pending"
            ),
            None,
        )

    def get_by_token_hash(self, token_hash: str):
        return next(
            (item for item in self.requests if item.token_hash == token_hash),
            None,
        )

    def update(self, request: StoreRegistrationRequest) -> None:
        for index, existing in enumerate(self.requests):
            if existing.id == request.id:
                self.requests[index] = request
                return


class FakeStoreRepository:
    def __init__(self):
        self.stores: list[Store] = []

    def save(self, store: Store) -> None:
        self.stores.append(store)

    def get_by_id(self, store_id: UUID) -> Store | None:
        return next(
            (store for store in self.stores if store.id == store_id),
            None,
        )

    def get_by_email(self, email: str):
        return next(
            (store for store in self.stores if store.email == email),
            None,
        )

    def update(self, store: Store) -> None:
        for index, existing in enumerate(self.stores):
            if existing.id == store.id:
                self.stores[index] = store
                return


class FakeEmailOutboxRepository:
    def __init__(self):
        self.messages: list[EmailOutboxMessage] = []

    def save(self, message: EmailOutboxMessage) -> None:
        self.messages.append(message)

    def get_by_id(self, message_id: UUID) -> EmailOutboxMessage | None:
        return next(
            (message for message in self.messages if message.id == message_id),
            None,
        )

    def get_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        return []

    def claim_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        return []

    def get_stale_processing(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        return []

    def update(
        self,
        message: EmailOutboxMessage,
        expected_claimed_at: datetime,
        expected_attempts: int,
    ) -> None:
        return None

    def count_sent_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        return 0

    def get_latest_sent_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        return None

    def count_created_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        return 0

    def get_latest_created_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        return None


class FakeEmailPayloadCipher:
    def __init__(self):
        self.plaintexts: list[bytes] = []

    def encrypt(self, plaintext: bytes) -> str:
        self.plaintexts.append(plaintext)
        return "encrypted-payload"

    def decrypt(self, ciphertext: str) -> bytes:
        raise NotImplementedError


class FakeUnitOfWork:
    def __init__(self):
        self.transaction_count = 0
        self.transaction_active = False

    @property
    def connection(self):
        return None

    @contextmanager
    def transaction(self):
        self.transaction_count += 1
        self.transaction_active = True
        try:
            yield None
        finally:
            self.transaction_active = False


def create_use_case(
    registration_repository=None,
    store_repository=None,
    outbox_repository=None,
    cipher=None,
    unit_of_work=None,
    clock=None,
    token_generator=None,
    confirmation_base_url="https://example.com/registration/confirm",
):
    registration_repository = registration_repository or FakeRegistrationRepository()
    store_repository = store_repository or FakeStoreRepository()
    outbox_repository = outbox_repository or FakeEmailOutboxRepository()
    cipher = cipher or FakeEmailPayloadCipher()
    unit_of_work = unit_of_work or FakeUnitOfWork()

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        email_outbox_repository=outbox_repository,
        email_payload_cipher=cipher,
        unit_of_work=unit_of_work,
        confirmation_base_url=confirmation_base_url,
        **({"clock": clock} if clock is not None else {}),
        token_generator=token_generator or (lambda _: "test-secret-token"),
    )

    return (
        use_case,
        registration_repository,
        store_repository,
        outbox_repository,
        cipher,
        unit_of_work,
    )


def test_create_registration_request_and_enqueue_confirmation_email():
    now = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    token = "test-secret-token"

    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        cipher,
        unit_of_work,
    ) = create_use_case(
        clock=lambda: now,
        token_generator=lambda _: token,
    )

    result = use_case.execute(
        name="Example Store",
        email="  STORE@EXAMPLE.COM ",
        phone="+123456789",
    )

    assert result is not None
    assert result.token == token
    assert unit_of_work.transaction_count == 1
    assert unit_of_work.transaction_active is False

    request = result.request

    assert isinstance(request.id, UUID)
    assert request.name == "Example Store"
    assert request.email == "store@example.com"
    assert request.phone == "+123456789"
    assert request.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert request.token_hash != token
    assert request.token_expires_at == now + timedelta(minutes=30)
    assert request.expires_at == now + timedelta(hours=24)
    assert registration_repository.requests == [request]

    assert len(outbox_repository.messages) == 1

    message = outbox_repository.messages[0]
    assert message.recipient_email == "store@example.com"
    assert message.encrypted_payload == "encrypted-payload"
    assert message.created_at == now

    assert len(cipher.plaintexts) == 1

    payload = json.loads(cipher.plaintexts[0].decode("utf-8"))
    confirmation_url = "https://example.com/registration/confirm#" + token

    assert payload["to"] == "store@example.com"
    assert payload["subject"] == EMAIL_SUBJECT
    assert payload["text"] == (
        "Для подтверждения регистрации магазина перейдите "
        f"по ссылке: {confirmation_url}"
    )
    assert payload["confirmation_url"] == confirmation_url


def test_does_not_create_request_for_existing_store_email():
    (
        use_case,
        registration_repository,
        store_repository,
        outbox_repository,
        cipher,
        unit_of_work,
    ) = create_use_case()

    store_repository.stores.append(
        Store.create(
            name="Existing Store",
            email="store@example.com",
        )
    )

    result = use_case.execute(
        name="Another Store",
        email="STORE@example.com",
    )

    assert result is None
    assert registration_repository.requests == []
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []
    assert unit_of_work.transaction_count == 1


def test_does_not_create_duplicate_pending_request():
    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        cipher,
        _,
    ) = create_use_case()

    existing_request = StoreRegistrationRequest.create(
        name="Existing Store",
        email="store@example.com",
        phone=None,
        token_hash="existing-hash",
        token_expires_at=datetime.now(UTC) + timedelta(minutes=30),
        expires_at=datetime.now(UTC) + timedelta(hours=24),
    )
    registration_repository.save(existing_request)

    result = use_case.execute(
        name="Another Store",
        email=" STORE@EXAMPLE.COM ",
    )

    assert result is None
    assert registration_repository.requests == [existing_request]
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []


def test_token_is_generated_with_32_bytes_entropy():
    received_sizes: list[int] = []

    def token_generator(size: int) -> str:
        received_sizes.append(size)
        return "generated-token"

    use_case, _, _, outbox_repository, _, _ = create_use_case(
        token_generator=token_generator,
    )

    result = use_case.execute(
        name="Example Store",
        email="store@example.com",
    )

    assert result is not None
    assert received_sizes == [32]
    assert len(outbox_repository.messages) == 1


def test_default_clock_returns_utc_aware_registration_dates():
    use_case, _, _, outbox_repository, _, _ = create_use_case(
        clock=None,
    )

    before = datetime.now(UTC)
    result = use_case.execute(
        name="Example Store",
        email="store@example.com",
    )
    after = datetime.now(UTC)

    assert result is not None
    assert result.request.token_expires_at.tzinfo is UTC
    assert result.request.expires_at.tzinfo is UTC
    assert before <= outbox_repository.messages[0].created_at <= after


def test_confirmation_base_url_removes_trailing_slashes():
    use_case, *_ = create_use_case(
        confirmation_base_url=("https://example.com/registration/confirm///"),
    )

    assert use_case.confirmation_base_url == (
        "https://example.com/registration/confirm"
    )


@pytest.mark.parametrize(
    "confirmation_base_url",
    ["", "   ", "/", "///"],
)
def test_confirmation_base_url_rejects_empty_values(
    confirmation_base_url: str,
):
    with pytest.raises(
        ValueError,
        match="Confirmation base URL must not be empty",
    ):
        create_use_case(
            confirmation_base_url=confirmation_base_url,
        )
