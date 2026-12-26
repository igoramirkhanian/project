import base64
import json
from datetime import UTC, datetime

from infrastructure.email_credential_recovery_notifier import (
    EMAIL_SUBJECT,
    EmailCredentialRecoveryNotifier,
)

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)


class FakeEmailOutboxRepository:
    def __init__(self):
        self.messages = []

    def save(self, message):
        self.messages.append(message)


class FakeEmailPayloadCipher:
    def __init__(self):
        self.plaintexts = []

    def encrypt(self, plaintext):
        self.plaintexts.append(plaintext)
        return base64.urlsafe_b64encode(plaintext).decode("ascii")

    def decrypt(self, ciphertext):
        return base64.urlsafe_b64decode(ciphertext.encode("ascii"))


def make_notifier():
    repository = FakeEmailOutboxRepository()
    cipher = FakeEmailPayloadCipher()

    notifier = EmailCredentialRecoveryNotifier(
        email_outbox_repository=repository,
        email_payload_cipher=cipher,
        clock=lambda: NOW,
    )

    return notifier, repository, cipher


def test_sends_encrypted_recovery_email_to_outbox():
    notifier, repository, cipher = make_notifier()

    notifier.send(" OWNER@EXAMPLE.COM ", "123456")

    assert len(repository.messages) == 1
    message = repository.messages[0]

    assert message.recipient_email == "owner@example.com"
    assert message.created_at == NOW
    assert message.encrypted_payload
    assert cipher.plaintexts


def test_payload_contains_recovery_subject_and_code():
    notifier, repository, cipher = make_notifier()

    notifier.send("owner@example.com", "123456")

    payload = json.loads(cipher.decrypt(repository.messages[0].encrypted_payload))

    assert payload == {
        "to": "owner@example.com",
        "subject": EMAIL_SUBJECT,
        "text": ("Код подтверждения восстановления доступа к магазину: 123456"),
    }


def test_does_not_store_confirmation_code_in_plaintext():
    notifier, repository, _ = make_notifier()

    notifier.send("owner@example.com", "123456")

    message = repository.messages[0]

    assert "123456" not in message.encrypted_payload
