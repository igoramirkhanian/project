import json
from datetime import UTC, datetime

from cryptography.fernet import Fernet

from application.send_pending_emails_use_case import (
    SendPendingEmailsUseCase,
)
from domain.email_outbox_message import EmailOutboxMessage
from domain.email_outbox_status import EmailOutboxStatus
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)


class FakeEmailSender:
    def __init__(self):
        self.sent_messages = []

    def send(self, recipient, subject, body):
        self.sent_messages.append((recipient, subject, body))


def test_worker_sends_email_and_persists_sent_status(tmp_path):
    database_path = tmp_path / "email_worker.db"
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    repository = SQLiteEmailOutboxRepository(database_path)

    cipher = FernetEmailPayloadCipher(Fernet.generate_key().decode("ascii"))

    payload = {
        "to": "store@example.com",
        "subject": "Confirm registration",
        "text": "Your confirmation link.",
    }

    encrypted_payload = cipher.encrypt(json.dumps(payload).encode("utf-8"))

    message = EmailOutboxMessage.create(
        recipient_email="store@example.com",
        encrypted_payload=encrypted_payload,
        now=now,
    )

    repository.save(message)

    sender = FakeEmailSender()

    use_case = SendPendingEmailsUseCase(
        email_outbox_repository=repository,
        email_payload_cipher=cipher,
        email_sender=sender,
        clock=lambda: now,
    )

    processed = use_case.execute()

    updated_message = repository.get_by_id(message.id)

    assert processed == 1
    assert sender.sent_messages == [
        (
            "store@example.com",
            "Confirm registration",
            "Your confirmation link.",
        )
    ]

    assert updated_message is not None
    assert updated_message.status == EmailOutboxStatus.SENT
    assert updated_message.attempts == 1
    assert updated_message.sent_at == now
    assert updated_message.claimed_at is None
