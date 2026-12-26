import json
from datetime import UTC, datetime, timedelta
from typing import cast

from application.email_delivery_error import EmailDeliveryError
from application.email_outbox_repository import EmailOutboxRepository
from application.email_payload_cipher import EmailPayloadCipher
from application.email_payload_decryption_error import (
    EmailPayloadDecryptionError,
)
from application.send_pending_emails_use_case import SendPendingEmailsUseCase, _utc_now
from domain.email_outbox_message import EmailOutboxMessage
from domain.email_outbox_status import EmailOutboxStatus


def test_utc_now_returns_timezone_aware_utc_datetime():
    result = _utc_now()

    assert result.tzinfo is not None
    assert result.utcoffset() == timedelta(0)


class FakeEmailOutboxRepository:
    def __init__(self, messages):
        self.messages = {message.id: message for message in messages}
        self.updated_messages = []
        self.stale_messages = []
        self.claim_limits = []

    def get_stale_processing(self, now, limit):
        return self.stale_messages[:limit]

    def claim_due(self, now, limit):
        self.claim_limits.append(limit)
        claimed: list[EmailOutboxMessage] = []

        for message in sorted(
            self.messages.values(),
            key=lambda item: (item.next_attempt_at, item.created_at),
        ):
            if len(claimed) >= limit:
                break

            updated = message.claim(now)

            if updated != message:
                self.messages[message.id] = updated
                claimed.append(updated)

        return claimed

    def update(self, message, expected_claimed_at, expected_attempts):
        current = self.messages.get(message.id)

        if current is None:
            return

        if (
            current.status != EmailOutboxStatus.PROCESSING
            or current.claimed_at != expected_claimed_at
            or current.attempts != expected_attempts
        ):
            return

        self.messages[message.id] = message
        self.updated_messages.append(message)

    def get_by_id(self, message_id):
        return self.messages.get(message_id)


class FakeEmailPayloadCipher:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.decrypted_values = []

    def encrypt(self, plaintext: bytes) -> str:
        return plaintext.decode("utf-8")

    def decrypt(self, ciphertext):
        self.decrypted_values.append(ciphertext)

        if self.error is not None:
            raise self.error

        if isinstance(self.payload, bytes):
            return self.payload

        return json.dumps(self.payload).encode("utf-8")


class FakeEmailSender:
    def __init__(self, error=None):
        self.error = error
        self.sent_messages = []

    def send(self, recipient, subject, body):
        if self.error is not None:
            raise self.error

        self.sent_messages.append((recipient, subject, body))


def create_message(now):
    return EmailOutboxMessage.create(
        recipient_email="store@example.com",
        encrypted_payload="encrypted-payload",
        now=now,
    )


def create_payload():
    return {
        "to": "store@example.com",
        "subject": "Подтверждение регистрации магазина",
        "text": "Перейдите по ссылке для подтверждения.",
    }


def create_use_case(repository, cipher, sender, now):
    return SendPendingEmailsUseCase(
        email_outbox_repository=repository,
        email_payload_cipher=cipher,
        email_sender=sender,
        clock=lambda: now,
    )


def test_send_pending_email_marks_message_as_sent():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1
    assert repository.claim_limits == [100]

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.SENT
    assert updated.sent_at == now
    assert updated.claimed_at is None
    assert updated.attempts == 1

    assert sender.sent_messages == [
        (
            "store@example.com",
            "Подтверждение регистрации магазина",
            "Перейдите по ссылке для подтверждения.",
        )
    ]


def test_temporary_smtp_error_schedules_retry():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender(EmailDeliveryError())

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.PENDING
    assert updated.next_attempt_at == now + timedelta(minutes=1)
    assert updated.claimed_at is None
    assert updated.attempts == 1
    assert updated.last_error_code == "smtp_temporary_failure"
    assert sender.sent_messages == []


def test_decryption_error_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(error=EmailPayloadDecryptionError())
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "email_payload_decryption_failed"
    assert sender.sent_messages == []


def test_payload_without_text_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)
    payload = create_payload()
    del payload["text"]

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(payload)
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_payload_with_blank_subject_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)
    payload = create_payload()
    payload["subject"] = "   "

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(payload)
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_payload_with_non_string_subject_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)
    payload = cast(dict[str, object], create_payload())
    payload["subject"] = None

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(payload)
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_payload_with_non_string_recipient_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)
    payload = cast(dict[str, object], create_payload())
    payload["to"] = None

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(payload)
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_payload_with_different_recipient_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)
    payload = create_payload()
    payload["to"] = "other@example.com"
    repository = FakeEmailOutboxRepository([message])
    sender = FakeEmailSender()
    use_case = create_use_case(
        repository,
        FakeEmailPayloadCipher(payload),
        sender,
        now,
    )

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_invalid_payload_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(b"not-json")
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.claimed_at is None
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_expired_claim_is_recovered_and_sent_in_same_execution():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    first_claim = message.claim(now)
    recovery_time = now + timedelta(seconds=60)

    repository = FakeEmailOutboxRepository([first_claim])
    repository.stale_messages = [first_claim]

    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()

    use_case = create_use_case(
        repository,
        cipher,
        sender,
        recovery_time,
    )

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.SENT
    assert updated.attempts == 2
    assert updated.sent_at == recovery_time
    assert updated.claimed_at is None
    assert len(sender.sent_messages) == 1


def test_fourth_smtp_failure_marks_message_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    message = EmailOutboxMessage(
        id=message.id,
        recipient_email=message.recipient_email,
        encrypted_payload=message.encrypted_payload,
        created_at=message.created_at,
        next_attempt_at=now,
        attempts=3,
    )

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender(error=EmailDeliveryError())

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.attempts == 4
    assert updated.claimed_at is None
    assert updated.last_error_code == "smtp_temporary_failure"


def test_unexpected_sender_error_propagates_and_keeps_claim():
    import pytest

    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender(error=RuntimeError("Unexpected error"))

    use_case = create_use_case(repository, cipher, sender, now)

    with pytest.raises(RuntimeError, match="Unexpected error"):
        use_case.execute()

    updated = repository.get_by_id(message.id)
    assert updated is not None

    assert updated.status == EmailOutboxStatus.PROCESSING
    assert updated.attempts == 1
    assert updated.claimed_at == now
    assert repository.updated_messages == []


def test_batch_limit_must_be_positive():
    import pytest

    with pytest.raises(
        ValueError,
        match=r"^Batch limit must be positive\.$",
    ):
        SendPendingEmailsUseCase(
            email_outbox_repository=cast(
                EmailOutboxRepository, FakeEmailOutboxRepository([])
            ),
            email_payload_cipher=cast(EmailPayloadCipher, FakeEmailPayloadCipher()),
            email_sender=FakeEmailSender(),
            batch_limit=0,
        )


class FakeEmailOutboxRepositoryWithoutClaimedAt(FakeEmailOutboxRepository):
    def claim_due(self, now, limit):
        return list(self.messages.values())


def test_message_without_claimed_at_is_skipped():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepositoryWithoutClaimedAt([message])

    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 0
    assert cipher.decrypted_values == []
    assert sender.sent_messages == []


def test_stale_message_without_claimed_at_is_skipped():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now + timedelta(hours=1))

    repository = FakeEmailOutboxRepository([message])
    repository.stale_messages = [message]

    use_case = create_use_case(
        repository,
        FakeEmailPayloadCipher(create_payload()),
        FakeEmailSender(),
        now,
    )

    assert use_case.execute() == 0
    assert repository.updated_messages == []


def test_non_dictionary_payload_is_marked_as_failed():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(["invalid", "payload"])
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1

    updated = repository.get_by_id(message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.last_error_code == "invalid_email_payload"
    assert sender.sent_messages == []


def test_batch_limit_of_one_is_allowed():
    SendPendingEmailsUseCase(
        email_outbox_repository=cast(
            EmailOutboxRepository, FakeEmailOutboxRepository([])
        ),
        email_payload_cipher=cast(EmailPayloadCipher, FakeEmailPayloadCipher()),
        email_sender=FakeEmailSender(),
        batch_limit=1,
    )


def test_message_without_claimed_at_does_not_stop_processing():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    invalid_message = create_message(now)
    valid_message = create_message(now)
    valid_message = valid_message.claim(now)

    repository = FakeEmailOutboxRepositoryWithoutClaimedAt(
        [invalid_message, valid_message]
    )
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 1
    assert cipher.decrypted_values == ["encrypted-payload"]
    assert sender.sent_messages == [
        (
            "store@example.com",
            "Подтверждение регистрации магазина",
            "Перейдите по ссылке для подтверждения.",
        )
    ]
    updated = repository.get_by_id(valid_message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.SENT


def test_execute_returns_total_number_of_processed_messages():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    messages = [create_message(now) for _ in range(3)]

    repository = FakeEmailOutboxRepository(messages)
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()

    use_case = create_use_case(repository, cipher, sender, now)

    assert use_case.execute() == 3
    assert len(sender.sent_messages) == 3
    assert len(cipher.decrypted_values) == 3


def test_stale_message_without_claimed_at_does_not_stop_recovery():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    invalid_message = create_message(now)
    stale_time = now - timedelta(seconds=60)
    valid_message = create_message(stale_time)
    valid_message = valid_message.claim(stale_time)

    repository = FakeEmailOutboxRepository([invalid_message, valid_message])
    repository.stale_messages = [invalid_message, valid_message]

    use_case = create_use_case(
        repository,
        FakeEmailPayloadCipher(create_payload()),
        FakeEmailSender(),
        now,
    )

    assert use_case.execute() == 2

    updated = repository.get_by_id(valid_message.id)
    assert updated is not None
    assert updated.status == EmailOutboxStatus.SENT
    assert updated.attempts == 2
    assert updated.claimed_at is None


def test_send_message_without_claimed_at_returns_without_processing():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now)

    repository = FakeEmailOutboxRepository([message])
    cipher = FakeEmailPayloadCipher(create_payload())
    sender = FakeEmailSender()
    use_case = create_use_case(repository, cipher, sender, now)

    use_case._send_message(message)

    assert cipher.decrypted_values == []
    assert sender.sent_messages == []
    assert repository.updated_messages == []


def test_stale_processing_message_with_active_claim_is_not_updated():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    message = create_message(now).claim(now)

    repository = FakeEmailOutboxRepository([message])
    repository.stale_messages = [message]

    use_case = create_use_case(
        repository,
        FakeEmailPayloadCipher(create_payload()),
        FakeEmailSender(),
        now,
    )

    assert use_case.execute() == 0
    assert repository.updated_messages == []
    assert repository.get_by_id(message.id) == message
