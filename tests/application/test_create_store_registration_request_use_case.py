import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.create_store_registration_request_use_case import (
    EMAIL_SUBJECT,
    CreateStoreRegistrationRequestUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest


class FakeChallengeProvider:
    def __init__(self, code: str = "123456"):
        self.code = code
        self.generated_count = 0
        self.digested_values: list[str] = []

    def generate(self) -> str:
        self.generated_count += 1
        return self.code

    def digest(self, value: str) -> str:
        self.digested_values.append(value)
        return f"digest:{value}"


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

    def get_due(self, now: datetime, limit: int):
        return []

    def claim_due(self, now: datetime, limit: int):
        return []

    def get_stale_processing(self, now: datetime, limit: int):
        return []

    def update(
        self,
        message: EmailOutboxMessage,
        expected_claimed_at: datetime,
        expected_attempts: int,
    ) -> None:
        return None

    def count_sent_since(self, recipient_email: str, since: datetime) -> int:
        return 0

    def get_latest_sent_at(self, recipient_email: str) -> datetime | None:
        return None

    def count_created_since(self, recipient_email: str, since: datetime) -> int:
        return 0

    def get_latest_created_at(self, recipient_email: str) -> datetime | None:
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
    challenge_provider=None,
    clock=None,
):
    registration_repository = registration_repository or FakeRegistrationRepository()
    store_repository = store_repository or FakeStoreRepository()
    outbox_repository = outbox_repository or FakeEmailOutboxRepository()
    cipher = cipher or FakeEmailPayloadCipher()
    unit_of_work = unit_of_work or FakeUnitOfWork()
    challenge_provider = challenge_provider or FakeChallengeProvider()

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        email_outbox_repository=outbox_repository,
        email_payload_cipher=cipher,
        unit_of_work=unit_of_work,
        challenge_provider=challenge_provider,
        **({"clock": clock} if clock is not None else {}),
    )

    return (
        use_case,
        registration_repository,
        store_repository,
        outbox_repository,
        cipher,
        unit_of_work,
        challenge_provider,
    )


def test_create_registration_request_and_enqueue_confirmation_email():
    now = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    code = "123456"

    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        cipher,
        unit_of_work,
        challenge_provider,
    ) = create_use_case(clock=lambda: now)

    result = use_case.execute(
        name="Example Store",
        email="  STORE@EXAMPLE.COM ",
        phone="+123456789",
    )

    assert result is not None
    assert result.code == code
    assert unit_of_work.transaction_count == 1
    assert unit_of_work.transaction_active is False

    request = result.request

    assert isinstance(request.id, UUID)
    assert request.name == "Example Store"
    assert request.email == "store@example.com"
    assert request.phone == "+123456789"
    assert request.token_hash == f"digest:{code}"
    assert request.token_hash != code
    assert challenge_provider.digested_values == [code]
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

    assert payload["to"] == "store@example.com"
    assert payload["subject"] == EMAIL_SUBJECT
    assert payload["text"] == ("Код подтверждения регистрации магазина: 123456")
    assert "confirmation_url" not in payload


def test_does_not_create_request_for_existing_store_email():
    (
        use_case,
        registration_repository,
        store_repository,
        outbox_repository,
        cipher,
        unit_of_work,
        challenge_provider,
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
    assert challenge_provider.generated_count == 0
    assert unit_of_work.transaction_count == 1


def test_does_not_create_duplicate_pending_request():
    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        cipher,
        _,
        challenge_provider,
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
    assert challenge_provider.generated_count == 0


def test_generates_and_digests_confirmation_code():
    provider = FakeChallengeProvider(code="654321")

    use_case, _, _, outbox_repository, _, _, _ = create_use_case(
        challenge_provider=provider,
    )

    result = use_case.execute(
        name="Example Store",
        email="store@example.com",
    )

    assert result is not None
    assert result.code == "654321"
    assert provider.generated_count == 1
    assert provider.digested_values == ["654321"]
    assert result.request.token_hash == "digest:654321"
    assert len(outbox_repository.messages) == 1


def test_default_clock_returns_utc_aware_registration_dates():
    use_case, _, _, outbox_repository, _, _, _ = create_use_case(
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


def test_expired_pending_request_allows_new_registration():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)

    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        _,
        _,
        challenge_provider,
    ) = create_use_case(clock=lambda: now)

    expired_request = StoreRegistrationRequest.create(
        name="Old Store",
        email="store@example.com",
        phone=None,
        token_hash="old-hash",
        token_expires_at=now - timedelta(hours=2),
        expires_at=now - timedelta(hours=1),
    )
    registration_repository.save(expired_request)

    result = use_case.execute(
        name="New Store",
        email="STORE@EXAMPLE.COM",
    )

    assert result is not None
    assert result.request.name == "New Store"
    assert result.request.email == "store@example.com"
    assert len(registration_repository.requests) == 2
    assert registration_repository.requests[0].status.value == "expired"
    assert registration_repository.requests[1] == result.request
    assert len(outbox_repository.messages) == 1
    assert challenge_provider.generated_count == 1


def test_multiple_expired_pending_requests_allow_new_registration():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)

    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        _,
        _,
        _,
    ) = create_use_case(clock=lambda: now)

    for index in range(2):
        registration_repository.save(
            StoreRegistrationRequest.create(
                name=f"Old Store {index}",
                email="store@example.com",
                phone=None,
                token_hash=f"old-hash-{index}",
                token_expires_at=now - timedelta(hours=2 + index),
                expires_at=now - timedelta(hours=1 + index),
            )
        )

    result = use_case.execute(
        name="New Store",
        email="store@example.com",
    )

    assert result is not None
    assert len(registration_repository.requests) == 3
    assert all(
        request.status.value == "expired"
        for request in registration_repository.requests[:2]
    )
    assert registration_repository.requests[2] == result.request
    assert len(outbox_repository.messages) == 1


def test_active_pending_request_after_expired_request_still_blocks_registration():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)

    (
        use_case,
        registration_repository,
        _,
        outbox_repository,
        cipher,
        _,
        challenge_provider,
    ) = create_use_case(clock=lambda: now)

    expired_request = StoreRegistrationRequest.create(
        name="Expired Store",
        email="store@example.com",
        phone=None,
        token_hash="expired-hash",
        token_expires_at=now - timedelta(hours=2),
        expires_at=now - timedelta(hours=1),
    )
    active_request = StoreRegistrationRequest.create(
        name="Active Store",
        email="store@example.com",
        phone=None,
        token_hash="active-hash",
        token_expires_at=now + timedelta(minutes=30),
        expires_at=now + timedelta(hours=24),
    )

    registration_repository.save(expired_request)
    registration_repository.save(active_request)

    result = use_case.execute(
        name="Another Store",
        email="store@example.com",
    )

    assert result is None
    assert registration_repository.requests[0].status.value == "expired"
    assert registration_repository.requests[1] == active_request
    assert len(registration_repository.requests) == 2
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []
    assert challenge_provider.generated_count == 0
