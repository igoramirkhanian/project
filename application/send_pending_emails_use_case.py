import json
from collections.abc import Callable
from datetime import UTC, datetime

from application.email_delivery_error import EmailDeliveryError
from application.email_outbox_repository import EmailOutboxRepository
from application.email_payload_cipher import EmailPayloadCipher
from application.email_payload_decryption_error import (
    EmailPayloadDecryptionError,
)
from application.email_sender import EmailSender
from domain.email_outbox_message import EmailOutboxMessage


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SendPendingEmailsUseCase:
    """Обрабатывает ожидающие отправки электронные письма."""

    def __init__(
        self,
        email_outbox_repository: EmailOutboxRepository,
        email_payload_cipher: EmailPayloadCipher,
        email_sender: EmailSender,
        clock: Callable[[], datetime] = _utc_now,
        batch_limit: int = 100,
    ) -> None:
        if batch_limit <= 0:
            raise ValueError("Batch limit must be positive.")

        self._email_outbox_repository = email_outbox_repository
        self._email_payload_cipher = email_payload_cipher
        self._email_sender = email_sender
        self._clock = clock
        self._batch_limit = batch_limit

    def execute(self) -> int:
        """Обработать готовые письма и вернуть число обработанных сообщений."""
        now = self._clock()

        self._release_stale_messages(now)

        messages = self._email_outbox_repository.claim_due(
            now,
            self._batch_limit,
        )

        processed = 0

        for message in messages:
            if message.claimed_at is None:
                continue

            self._send_message(message)
            processed += 1

        return processed

    def _release_stale_messages(self, now: datetime) -> None:
        stale_messages = self._email_outbox_repository.get_stale_processing(
            now,
            self._batch_limit,
        )

        for message in stale_messages:
            if message.claimed_at is None:
                continue

            released = message.release_expired_claim(now)

            if released != message:
                self._email_outbox_repository.update(
                    released,
                    expected_claimed_at=message.claimed_at,
                    expected_attempts=message.attempts,
                )

    def _send_message(self, message: EmailOutboxMessage) -> None:
        expected_claimed_at = message.claimed_at

        if expected_claimed_at is None:
            return

        expected_attempts = message.attempts

        try:
            payload_bytes = self._email_payload_cipher.decrypt(
                message.encrypted_payload
            )
        except EmailPayloadDecryptionError:
            self._update_message(
                message.fail_permanently("email_payload_decryption_failed"),
                expected_claimed_at,
                expected_attempts,
            )
            return

        try:
            payload = json.loads(payload_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._update_message(
                message.fail_permanently("invalid_email_payload"),
                expected_claimed_at,
                expected_attempts,
            )
            return

        if not self._is_valid_payload(payload, message.recipient_email):
            self._update_message(
                message.fail_permanently("invalid_email_payload"),
                expected_claimed_at,
                expected_attempts,
            )
            return

        try:
            self._email_sender.send(
                payload["to"],
                payload["subject"],
                payload["text"],
            )
        except EmailDeliveryError:
            updated = message.register_failure(
                self._clock(),
                "smtp_temporary_failure",
            )
        else:
            updated = message.mark_sent(self._clock())

        self._update_message(
            updated,
            expected_claimed_at,
            expected_attempts,
        )

    @staticmethod
    def _is_valid_payload(payload: object, recipient_email: str) -> bool:
        if not isinstance(payload, dict):
            return False

        return (
            payload.get("to") == recipient_email
            and isinstance(payload.get("to"), str)
            and isinstance(payload.get("subject"), str)
            and bool(payload["subject"].strip())
            and isinstance(payload.get("text"), str)
            and bool(payload["text"].strip())
        )

    def _update_message(
        self,
        message: EmailOutboxMessage,
        expected_claimed_at: datetime,
        expected_attempts: int,
    ) -> None:
        self._email_outbox_repository.update(
            message,
            expected_claimed_at=expected_claimed_at,
            expected_attempts=expected_attempts,
        )
