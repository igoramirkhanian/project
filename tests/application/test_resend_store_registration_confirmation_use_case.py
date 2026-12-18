import hashlib
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from application.resend_store_registration_confirmation_use_case import (
    ResendStoreRegistrationConfirmationUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.registration_status import RegistrationStatus
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest


class FakeRegistrationRepository:
    def __init__(self, request):
        self.request = request
        self.updated_requests = []

    def save(self, request):
        self.request = request

    def get_by_id(self, request_id):
        if self.request.id == request_id:
            return self.request
        return None

    def get_pending_by_email(self, email):
        if self.request.email == email:
            return self.request
        return None

    def get_by_token_hash(self, token_hash):
        if self.request.token_hash == token_hash:
            return self.request
        return None

    def update(self, request):
        self.request = request
        self.updated_requests.append(request)


class FakeStoreRepository:
    def get_by_id(self, store_id):
        return None

    def get_by_email(self, email) -> Store | None:
        return None

    def save(self, store):
        pass

    def update(self, store):
        pass


class FakeEmailOutboxRepository:
    def __init__(self):
        self.messages = []

    def save(self, message):
        self.messages.append(message)

    def get_by_id(self, message_id):
        return None

    def get_due(self, now, limit):
        return []

    def claim_due(self, now, limit):
        return []

    def get_stale_processing(self, now, limit):
        return []

    def update(self, message, expected_claimed_at, expected_attempts):
        pass

    def count_sent_since(self, recipient_email, since):
        return 0

    def get_latest_sent_at(self, recipient_email):
        return None

    def get_latest_created_at(self, recipient_email):
        messages = [
            message
            for message in self.messages
            if message.recipient_email == recipient_email
        ]
        if not messages:
            return None
        return max(message.created_at for message in messages)

    def count_created_since(self, recipient_email, since):
        return sum(
            1
            for message in self.messages
            if message.recipient_email == recipient_email
            and message.created_at >= since
        )


class FakeEmailPayloadCipher:
    def __init__(self):
        self.plaintexts = []

    def encrypt(self, plaintext):
        self.plaintexts.append(plaintext)
        return "encrypted-payload"

    def decrypt(self, ciphertext):
        raise NotImplementedError


class FakeUnitOfWork:
    def __init__(self):
        self.transaction_count = 0

    @property
    def connection(self):
        return None

    @contextmanager
    def transaction(self):
        self.transaction_count += 1
        yield None


def test_resend_confirmation_replaces_token_and_enqueues_encrypted_email():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    old_request_expiration = now + timedelta(hours=12)

    request = StoreRegistrationRequest(
        id=uuid4(),
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
        token_hash="old-token-hash",
        token_expires_at=now - timedelta(minutes=5),
        expires_at=old_request_expiration,
        created_at=now - timedelta(hours=12),
    )

    registration_repository = FakeRegistrationRepository(request)
    outbox_repository = FakeEmailOutboxRepository()
    cipher = FakeEmailPayloadCipher()
    unit_of_work = FakeUnitOfWork()
    new_token = "new-secret-token"
    generated_token_lengths = []

    def token_generator(length):
        generated_token_lengths.append(length)
        return new_token

    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=registration_repository,
        store_repository=FakeStoreRepository(),
        email_outbox_repository=outbox_repository,
        email_payload_cipher=cipher,
        unit_of_work=unit_of_work,
        confirmation_base_url="https://example.com/registration/confirm",
        clock=lambda: now,
        token_generator=token_generator,
    )

    result = use_case.execute("  STORE@EXAMPLE.COM ")

    assert result is True
    assert generated_token_lengths == [32]
    assert unit_of_work.transaction_count == 1

    updated_request = registration_repository.request

    assert (
        updated_request.token_hash
        == hashlib.sha256(new_token.encode("utf-8")).hexdigest()
    )
    assert updated_request.token_hash != new_token
    assert updated_request.token_hash != "old-token-hash"
    assert updated_request.token_expires_at == now + timedelta(minutes=30)
    assert updated_request.expires_at == old_request_expiration

    assert len(outbox_repository.messages) == 1

    message = outbox_repository.messages[0]
    assert isinstance(message, EmailOutboxMessage)
    assert message.recipient_email == "store@example.com"
    assert message.encrypted_payload == "encrypted-payload"
    assert message.created_at == now

    assert len(cipher.plaintexts) == 1
    assert "Подтверждение регистрации магазина".encode() in (cipher.plaintexts[0])
    assert b"\\u041f" not in cipher.plaintexts[0]

    payload = json.loads(cipher.plaintexts[0].decode("utf-8"))

    assert payload["to"] == "store@example.com"
    assert payload["subject"] == "Подтверждение регистрации магазина"
    assert payload["text"] == (
        "Для подтверждения регистрации магазина перейдите "
        f"по ссылке: https://example.com/registration/confirm#{new_token}"
    )
    assert payload["confirmation_url"] == (
        "https://example.com/registration/confirm#" + new_token
    )


def create_resend_use_case(
    now,
    request,
    outbox_repository=None,
    token_generator=None,
):
    registration_repository = FakeRegistrationRepository(request)
    outbox_repository = outbox_repository or FakeEmailOutboxRepository()
    cipher = FakeEmailPayloadCipher()
    unit_of_work = FakeUnitOfWork()

    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=registration_repository,
        store_repository=FakeStoreRepository(),
        email_outbox_repository=outbox_repository,
        email_payload_cipher=cipher,
        unit_of_work=unit_of_work,
        confirmation_base_url="https://example.com/registration/confirm",
        clock=lambda: now,
        token_generator=token_generator or (lambda _: "new-secret-token"),
    )

    return (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    )


def create_registration_request(now, **overrides):
    values = {
        "id": uuid4(),
        "name": "Example Store",
        "email": "store@example.com",
        "phone": "+123456789",
        "token_hash": "old-token-hash",
        "token_expires_at": now - timedelta(minutes=5),
        "expires_at": now + timedelta(hours=12),
        "created_at": now - timedelta(hours=12),
    }
    values.update(overrides)
    return StoreRegistrationRequest(**values)


def test_resend_confirmation_is_rejected_during_cooldown():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(now)

    outbox_repository = FakeEmailOutboxRepository()
    outbox_repository.messages.append(
        EmailOutboxMessage.create(
            recipient_email="store@example.com",
            encrypted_payload="previous-payload",
            now=now - timedelta(seconds=59),
        )
    )

    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    ) = create_resend_use_case(
        now,
        request,
        outbox_repository=outbox_repository,
    )

    result = use_case.execute("store@example.com")

    assert result is False
    assert registration_repository.request == request
    assert len(outbox_repository.messages) == 1
    assert cipher.plaintexts == []


def test_resend_confirmation_is_allowed_at_exact_cooldown_boundary():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(now)

    outbox_repository = FakeEmailOutboxRepository()
    outbox_repository.messages.append(
        EmailOutboxMessage.create(
            recipient_email="store@example.com",
            encrypted_payload="previous-payload",
            now=now - timedelta(seconds=60),
        )
    )

    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    ) = create_resend_use_case(
        now,
        request,
        outbox_repository=outbox_repository,
    )

    result = use_case.execute("store@example.com")

    assert result is True
    assert registration_repository.request != request
    assert len(outbox_repository.messages) == 2
    assert outbox_repository.messages[-1].created_at == now
    assert len(cipher.plaintexts) == 1


def test_resend_confirmation_is_rejected_after_five_emails_in_one_hour():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(now)

    outbox_repository = FakeEmailOutboxRepository()

    for minutes_ago in (10, 20, 30, 40, 50):
        outbox_repository.messages.append(
            EmailOutboxMessage.create(
                recipient_email="store@example.com",
                encrypted_payload="previous-payload",
                now=now - timedelta(minutes=minutes_ago),
            )
        )

    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    ) = create_resend_use_case(
        now,
        request,
        outbox_repository=outbox_repository,
    )

    result = use_case.execute("store@example.com")

    assert result is False
    assert registration_repository.request == request
    assert len(outbox_repository.messages) == 5
    assert cipher.plaintexts == []


def test_resend_confirmation_is_rejected_for_expired_request():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        expires_at=now,
    )
    generated_tokens = []

    def token_generator(length):
        generated_tokens.append(length)
        return "confirmation-token"

    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    ) = create_resend_use_case(
        now,
        request,
        token_generator=token_generator,
    )

    result = use_case.execute("store@example.com")

    assert result is False
    assert registration_repository.request == request
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []
    assert generated_tokens == []


def test_resend_confirmation_is_rejected_after_max_failed_attempts():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        failed_attempts=10,
    )
    generated_tokens = []

    def token_generator(length):
        generated_tokens.append(length)
        return "confirmation-token"

    (
        use_case,
        registration_repository,
        outbox_repository,
        cipher,
    ) = create_resend_use_case(
        now,
        request,
        token_generator=token_generator,
    )

    result = use_case.execute("store@example.com")

    assert result is False
    assert registration_repository.request == request
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []
    assert generated_tokens == []


def test_resend_confirmation_uses_default_utc_clock():
    now = datetime.now(UTC)
    request = create_registration_request(
        now,
        expires_at=now + timedelta(hours=1),
    )

    registration_repository = FakeRegistrationRepository(request)
    outbox_repository = FakeEmailOutboxRepository()

    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=registration_repository,
        store_repository=FakeStoreRepository(),
        email_outbox_repository=outbox_repository,
        email_payload_cipher=FakeEmailPayloadCipher(),
        unit_of_work=FakeUnitOfWork(),
        confirmation_base_url="https://example.com/registration/confirm",
        token_generator=lambda _: "new-secret-token",
    )

    before = datetime.now(UTC)
    assert use_case.execute("store@example.com") is True
    after = datetime.now(UTC)

    assert len(outbox_repository.messages) == 1
    assert before <= outbox_repository.messages[0].created_at <= after


def test_resend_confirmation_is_rejected_for_existing_store():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(now)

    use_case, registration_repository, outbox_repository, cipher = (
        create_resend_use_case(now, request)
    )

    class ExistingStoreRepository(FakeStoreRepository):
        def get_by_email(self, email):
            return Store.create(email=email)

    use_case.store_repository = ExistingStoreRepository()

    assert use_case.execute("store@example.com") is False
    assert registration_repository.request == request
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []


def test_resend_confirmation_is_rejected_when_request_does_not_exist():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(now)

    use_case, registration_repository, outbox_repository, cipher = (
        create_resend_use_case(now, request)
    )
    registration_repository.get_pending_by_email = lambda email: None

    assert use_case.execute("store@example.com") is False
    assert registration_repository.request == request
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []


def test_confirmation_base_url_removes_trailing_slashes():
    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=FakeRegistrationRepository(None),
        store_repository=FakeStoreRepository(),
        email_outbox_repository=FakeEmailOutboxRepository(),
        email_payload_cipher=FakeEmailPayloadCipher(),
        unit_of_work=FakeUnitOfWork(),
        confirmation_base_url="https://example.com/registration/confirm///",
    )

    assert use_case.confirmation_base_url == "https://example.com/registration/confirm"


def test_confirmation_base_url_preserves_leading_scheme_slashes():
    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=FakeRegistrationRepository(None),
        store_repository=FakeStoreRepository(),
        email_outbox_repository=FakeEmailOutboxRepository(),
        email_payload_cipher=FakeEmailPayloadCipher(),
        unit_of_work=FakeUnitOfWork(),
        confirmation_base_url="https://example.com/confirm///",
    )

    assert use_case.confirmation_base_url.startswith("https://")
    assert use_case.confirmation_base_url == "https://example.com/confirm"


def test_confirmation_base_url_preserves_trailing_x_characters():
    use_case = ResendStoreRegistrationConfirmationUseCase(
        registration_repository=FakeRegistrationRepository(None),
        store_repository=FakeStoreRepository(),
        email_outbox_repository=FakeEmailOutboxRepository(),
        email_payload_cipher=FakeEmailPayloadCipher(),
        unit_of_work=FakeUnitOfWork(),
        confirmation_base_url="https://example.com/confirmXXX///",
    )

    assert use_case.confirmation_base_url == "https://example.com/confirmXXX"


def test_resend_confirmation_checks_store_by_normalized_email():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        expires_at=now + timedelta(hours=1),
    )

    class CapturingStoreRepository(FakeStoreRepository):
        def __init__(self):
            self.checked_email = None

        def get_by_email(self, email):
            self.checked_email = email

    use_case, _, _, _ = create_resend_use_case(now, request)
    store_repository = CapturingStoreRepository()
    use_case.store_repository = store_repository

    use_case.execute(" STORE@EXAMPLE.COM ")

    assert store_repository.checked_email == "store@example.com"


def test_resend_confirmation_does_not_generate_token_for_expired_request():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        expires_at=now - timedelta(seconds=1),
    )
    generated_tokens = []

    def token_generator(length):
        generated_tokens.append(length)
        return "new-secret-token"

    use_case, _, outbox_repository, cipher = create_resend_use_case(
        now,
        request,
        token_generator=token_generator,
    )

    assert use_case.execute("store@example.com") is False
    assert generated_tokens == []
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []


def test_resend_confirmation_is_rejected_for_non_pending_request():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        status=RegistrationStatus.VERIFIED,
        failed_attempts=0,
        expires_at=now + timedelta(hours=1),
    )

    use_case, _, outbox_repository, cipher = create_resend_use_case(
        now,
        request,
    )

    assert use_case.execute("store@example.com") is False
    assert outbox_repository.messages == []
    assert cipher.plaintexts == []


def test_resend_confirmation_does_not_generate_token_for_non_pending_request():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    request = create_registration_request(
        now,
        status=RegistrationStatus.VERIFIED,
        failed_attempts=0,
        expires_at=now + timedelta(hours=1),
    )
    generated_tokens = []

    def token_generator(length):
        generated_tokens.append(length)
        return "new-secret-token"

    use_case, _, _, _ = create_resend_use_case(
        now,
        request,
        token_generator=token_generator,
    )

    assert use_case.execute("store@example.com") is False
    assert generated_tokens == []
