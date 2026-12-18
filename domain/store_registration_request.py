from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from domain.registration_status import RegistrationStatus

MAX_FAILED_ATTEMPTS = 10


@dataclass(frozen=True)
class StoreRegistrationRequest:
    id: UUID
    name: str
    email: str
    token_hash: str
    token_expires_at: datetime
    expires_at: datetime
    phone: str | None = None
    status: RegistrationStatus = RegistrationStatus.PENDING
    failed_attempts: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    verified_at: datetime | None = None
    store_id: UUID | None = None

    @classmethod
    def create(
        cls,
        name: str,
        email: str,
        token_hash: str,
        token_expires_at: datetime,
        expires_at: datetime,
        phone: str | None = None,
    ) -> "StoreRegistrationRequest":
        return cls(
            id=uuid4(),
            name=name,
            email=email,
            phone=phone,
            token_hash=token_hash,
            token_expires_at=token_expires_at,
            expires_at=expires_at,
        )

    def can_be_confirmed(self, now: datetime) -> bool:
        return (
            self.status == RegistrationStatus.PENDING
            and self.failed_attempts < MAX_FAILED_ATTEMPTS
            and now < self.token_expires_at
            and now < self.expires_at
        )

    def register_failed_attempt(self) -> "StoreRegistrationRequest":
        if self.failed_attempts >= MAX_FAILED_ATTEMPTS:
            return self

        return replace(
            self,
            failed_attempts=self.failed_attempts + 1,
        )

    def mark_expired(
        self,
        now: datetime,
    ) -> "StoreRegistrationRequest":
        if self.status != RegistrationStatus.PENDING or now < self.expires_at:
            return self

        return replace(
            self,
            status=RegistrationStatus.EXPIRED,
        )

    def mark_verified(
        self,
        store_id: UUID,
        now: datetime,
    ) -> "StoreRegistrationRequest":
        if not self.can_be_confirmed(now):
            return self

        return replace(
            self,
            status=RegistrationStatus.VERIFIED,
            verified_at=now,
            store_id=store_id,
        )

    def replace_confirmation_token(
        self,
        token_hash: str,
        token_expires_at: datetime,
        now: datetime,
    ) -> "StoreRegistrationRequest":
        if (
            self.status != RegistrationStatus.PENDING
            or self.failed_attempts >= MAX_FAILED_ATTEMPTS
            or now >= self.expires_at
        ):
            return self

        return replace(
            self,
            token_hash=token_hash,
            token_expires_at=token_expires_at,
        )
