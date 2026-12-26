import json
from collections.abc import Callable
from datetime import UTC, datetime

from application.confirmation_notifier import ConfirmationNotifier
from application.email_outbox_writer import EmailOutboxWriter
from application.email_payload_cipher import EmailPayloadCipher
from domain.email_outbox_message import EmailOutboxMessage

EMAIL_SUBJECT = "Восстановление доступа к магазину"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class EmailCredentialRecoveryNotifier(ConfirmationNotifier):
    def __init__(
        self,
        email_outbox_repository: EmailOutboxWriter,
        email_payload_cipher: EmailPayloadCipher,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.email_outbox_repository = email_outbox_repository
        self.email_payload_cipher = email_payload_cipher
        self.clock = clock

    def send(self, destination: str, code: str) -> None:
        normalized_email = destination.strip().lower()

        payload = {
            "to": normalized_email,
            "subject": EMAIL_SUBJECT,
            "text": ("Код подтверждения восстановления доступа к магазину: " f"{code}"),
        }

        encrypted_payload = self.email_payload_cipher.encrypt(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
        )

        message = EmailOutboxMessage.create(
            recipient_email=normalized_email,
            encrypted_payload=encrypted_payload,
            now=self.clock(),
        )

        self.email_outbox_repository.save(message)
