from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from domain.credential_rotation_status import CredentialRotationStatus


@dataclass(frozen=True)
class CredentialRotationRequest:
    id: UUID
    operation_id: UUID
    store_id: UUID
    new_key_hash: str
    challenge_hash: str
    expires_at: datetime
    created_at: datetime
    failed_attempts: int = 0
    status: CredentialRotationStatus = CredentialRotationStatus.PENDING
    completed_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        operation_id: UUID,
        store_id: UUID,
        new_key_hash: str,
        challenge_hash: str,
        expires_at: datetime,
        created_at: datetime | None = None,
    ) -> "CredentialRotationRequest":
        if not new_key_hash:
            raise ValueError("New key hash is required")
        if not challenge_hash:
            raise ValueError("Challenge hash is required")

        return cls(
            id=uuid4(),
            operation_id=operation_id,
            store_id=store_id,
            new_key_hash=new_key_hash,
            challenge_hash=challenge_hash,
            expires_at=expires_at,
            created_at=created_at or datetime.now(UTC),
        )

    def record_failed_attempt(
        self,
        max_attempts: int,
    ) -> "CredentialRotationRequest":
        if self.status != CredentialRotationStatus.PENDING:
            raise ValueError("Rotation request is not pending")
        if max_attempts < 1:
            raise ValueError("Maximum attempts must be positive")

        failed_attempts = self.failed_attempts + 1
        status = (
            CredentialRotationStatus.LOCKED
            if failed_attempts >= max_attempts
            else self.status
        )

        return replace(
            self,
            failed_attempts=failed_attempts,
            status=status,
        )

    def mark_completed(
        self,
        completed_at: datetime,
    ) -> "CredentialRotationRequest":
        if self.status != CredentialRotationStatus.PENDING:
            raise ValueError("Rotation request is not pending")
        if completed_at >= self.expires_at:
            raise ValueError("Rotation request has expired")

        return replace(
            self,
            status=CredentialRotationStatus.COMPLETED,
            completed_at=completed_at,
        )

    def mark_expired(
        self,
        expired_at: datetime,
    ) -> "CredentialRotationRequest":
        if self.status != CredentialRotationStatus.PENDING:
            raise ValueError("Rotation request is not pending")
        if expired_at < self.expires_at:
            raise ValueError("Rotation request has not expired")

        return replace(
            self,
            status=CredentialRotationStatus.EXPIRED,
        )
