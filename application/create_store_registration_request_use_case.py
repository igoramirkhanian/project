import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.store_repository import StoreRepository
from domain.store_registration_request import StoreRegistrationRequest

TOKEN_TTL = timedelta(minutes=30)
REQUEST_TTL = timedelta(hours=24)
TOKEN_ENTROPY_BYTES = 32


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
        clock: Callable[[], datetime] = _utc_now,
        token_generator: Callable[[int], str] = secrets.token_urlsafe,
    ):
        self.registration_repository = registration_repository
        self.store_repository = store_repository
        self.clock = clock
        self.token_generator = token_generator

    def execute(
        self,
        name: str,
        email: str,
        phone: str | None = None,
    ) -> CreatedStoreRegistrationRequest | None:
        normalized_email = email.strip().lower()

        if self.store_repository.get_by_email(normalized_email):
            return None

        if self.registration_repository.get_pending_by_email(normalized_email):
            return None

        now = self.clock()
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

        self.registration_repository.save(request)

        return CreatedStoreRegistrationRequest(
            request=request,
            token=token,
        )
