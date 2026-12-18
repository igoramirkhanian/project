import hashlib
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from application.email_outbox_repository import EmailOutboxRepository
from application.email_payload_cipher import EmailPayloadCipher
from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.email_outbox_message import EmailOutboxMessage
from domain.store_registration_request import StoreRegistrationRequest

TOKEN_TTL = timedelta(minutes=30)
REQUEST_TTL = timedelta(hours=24)
TOKEN_ENTROPY_BYTES = 32

EMAIL_SUBJECT = "Подтверждение регистрации магазина"


@dataclass(frozen=True)
class CreatedStoreRegistrationRequest:
    request: StoreRegistrationRequest
    token: str


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CreateStoreRegistrationRequestUseCase:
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
        normalized_confirmation_base_url = confirmation_base_url.strip().rstrip("/")
        if not normalized_confirmation_base_url:
            raise ValueError("Confirmation base URL must not be empty")

        self.confirmation_base_url = normalized_confirmation_base_url
        self.clock = clock
        self.token_generator = token_generator

    def execute(
        self,
        name: str,
        email: str,
        phone: str | None = None,
    ) -> CreatedStoreRegistrationRequest | None:
        normalized_email = email.strip().lower()
        now = self.clock()

        with self.unit_of_work.transaction():
            if self.store_repository.get_by_email(normalized_email):
                return None

            if self.registration_repository.get_pending_by_email(normalized_email):
                return None

            token = self.token_generator(TOKEN_ENTROPY_BYTES)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

            request = StoreRegistrationRequest.create(
                name=name,
                email=normalized_email,
                phone=phone,
                token_hash=token_hash,
                token_expires_at=now + TOKEN_TTL,
                expires_at=now + REQUEST_TTL,
            )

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

            self.registration_repository.save(request)
            self.email_outbox_repository.save(message)

        return CreatedStoreRegistrationRequest(
            request=request,
            token=token,
        )
