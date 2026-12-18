import hashlib
import json
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from application.email_outbox_repository import EmailOutboxRepository
from application.email_payload_cipher import EmailPayloadCipher
from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.email_outbox_message import EmailOutboxMessage
from domain.registration_status import RegistrationStatus
from domain.store_registration_request import (
    MAX_FAILED_ATTEMPTS,
)

TOKEN_TTL = timedelta(minutes=30)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_EMAILS_PER_HOUR = 5
EMAIL_RATE_LIMIT_WINDOW = timedelta(hours=1)

EMAIL_SUBJECT = "Подтверждение регистрации магазина"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ResendStoreRegistrationConfirmationUseCase:
    def __init__(
        self,
        registration_repository: StoreRegistrationRequestRepository,
        store_repository: StoreRepository,
        email_outbox_repository: EmailOutboxRepository,
        email_payload_cipher: EmailPayloadCipher,
        unit_of_work: UnitOfWork,
        confirmation_base_url: str,
        clock: Callable[[], datetime] = _utc_now,
        token_generator: Callable[[int], str] = secrets.token_urlsafe,
    ):
        self.registration_repository = registration_repository
        self.store_repository = store_repository
        self.email_outbox_repository = email_outbox_repository
        self.email_payload_cipher = email_payload_cipher
        self.unit_of_work = unit_of_work
        self.confirmation_base_url = confirmation_base_url.rstrip("/")
        self.clock = clock
        self.token_generator = token_generator

    def execute(self, email: str) -> bool:
        normalized_email = email.strip().lower()
        now = self.clock()

        with self.unit_of_work.transaction():
            if self.store_repository.get_by_email(normalized_email):
                return False

            request = self.registration_repository.get_pending_by_email(
                normalized_email
            )

            if request is None:
                return False

            if (
                request.status != RegistrationStatus.PENDING
                or request.failed_attempts >= MAX_FAILED_ATTEMPTS
                or now >= request.expires_at
            ):
                return False

            latest_created_at = self.email_outbox_repository.get_latest_created_at(
                normalized_email
            )

            if (
                latest_created_at is not None
                and now - latest_created_at < RESEND_COOLDOWN
            ):
                return False

            created_since = self.email_outbox_repository.count_created_since(
                normalized_email,
                now - EMAIL_RATE_LIMIT_WINDOW,
            )

            if created_since >= MAX_EMAILS_PER_HOUR:
                return False

            token = self.token_generator(32)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

            updated_request = request.replace_confirmation_token(
                token_hash=token_hash,
                token_expires_at=now + TOKEN_TTL,
                now=now,
            )

            if updated_request is request:
                return False

            confirmation_url = f"{self.confirmation_base_url}#{token}"

            payload = {
                "to": normalized_email,
                "subject": EMAIL_SUBJECT,
                "text": (
                    "Для подтверждения регистрации магазина перейдите "
                    f"по ссылке: {confirmation_url}"
                ),
                "confirmation_url": confirmation_url,
            }

            encrypted_payload = self.email_payload_cipher.encrypt(
                json.dumps(payload, ensure_ascii=False).encode("utf-8")
            )

            message = EmailOutboxMessage.create(
                recipient_email=normalized_email,
                encrypted_payload=encrypted_payload,
                now=now,
            )

            self.registration_repository.update(updated_request)
            self.email_outbox_repository.save(message)

        return True
