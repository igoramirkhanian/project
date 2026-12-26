from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from domain.store_deletion_status import StoreDeletionStatus


@dataclass(frozen=True)
class StoreDeletionRequest:
    id: UUID
    operation_id: UUID
    store_id: UUID
    email: str
    challenge_hash: str
    expires_at: datetime
    created_at: datetime
    failed_attempts: int = 0
    status: StoreDeletionStatus = StoreDeletionStatus.PENDING
    confirmed_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        operation_id: UUID,
        store_id: UUID,
        email: str,
        challenge_hash: str,
        expires_at: datetime,
        created_at: datetime | None = None,
    ) -> "StoreDeletionRequest":
        normalized_email = email.strip().lower()

        if not normalized_email:
            raise ValueError("Email is required")
        if not challenge_hash:
            raise ValueError("Challenge hash is required")

        return cls(
            id=uuid4(),
            operation_id=operation_id,
            store_id=store_id,
            email=normalized_email,
            challenge_hash=challenge_hash,
            expires_at=expires_at,
            created_at=created_at or datetime.now(UTC),
        )

    def record_failed_attempt(
        self,
        max_attempts: int,
    ) -> "StoreDeletionRequest":
        if self.status != StoreDeletionStatus.PENDING:
            raise ValueError("Deletion request is not pending")
        if max_attempts < 1:
            raise ValueError("Maximum attempts must be positive")

        failed_attempts = self.failed_attempts + 1
        status = (
            StoreDeletionStatus.LOCKED
            if failed_attempts >= max_attempts
            else self.status
        )

        return replace(
            self,
            failed_attempts=failed_attempts,
            status=status,
        )

    def mark_confirmed(
        self,
        confirmed_at: datetime,
    ) -> "StoreDeletionRequest":
        if self.status != StoreDeletionStatus.PENDING:
            raise ValueError("Deletion request is not pending")
        if confirmed_at >= self.expires_at:
            raise ValueError("Deletion request has expired")

        return replace(
            self,
            status=StoreDeletionStatus.CONFIRMED,
            confirmed_at=confirmed_at,
        )

    def mark_expired(
        self,
        expired_at: datetime,
    ) -> "StoreDeletionRequest":
        if self.status != StoreDeletionStatus.PENDING:
            raise ValueError("Deletion request is not pending")
        if expired_at < self.expires_at:
            raise ValueError("Deletion request has not expired")

        return replace(
            self,
            status=StoreDeletionStatus.EXPIRED,
        )

    def mark_completed(self) -> "StoreDeletionRequest":
        if self.status != StoreDeletionStatus.CONFIRMED:
            raise ValueError("Deletion request is not confirmed")

        return replace(
            self,
            status=StoreDeletionStatus.COMPLETED,
        )
