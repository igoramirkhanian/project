import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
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

EMAIL_SUBJECT = "Подтверждение регистрации магазина"


@dataclass(frozen=True)
class CreatedStoreRegistrationRequest:
    request: StoreRegistrationRequest
    code: str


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
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.registration_repository = registration_repository
        self.store_repository = store_repository
        self.email_outbox_repository = email_outbox_repository
        self.email_payload_cipher = email_payload_cipher
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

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

            while True:
                existing_request = self.registration_repository.get_pending_by_email(
                    normalized_email
                )

                if existing_request is None:
                    break

                expired_request = existing_request.mark_expired(now)

                if expired_request == existing_request:
                    return None

                self.registration_repository.update(expired_request)

            code = self.challenge_provider.generate()
            code_hash = self.challenge_provider.digest(code)

            request = StoreRegistrationRequest.create(
                name=name,
                email=normalized_email,
                phone=phone,
                token_hash=code_hash,
                token_expires_at=now + TOKEN_TTL,
                expires_at=now + REQUEST_TTL,
            )

            payload = {
                "to": normalized_email,
                "subject": EMAIL_SUBJECT,
                "text": ("Код подтверждения регистрации магазина: " f"{code}"),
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
            code=code,
        )
