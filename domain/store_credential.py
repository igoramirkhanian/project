from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4


@dataclass(frozen=True)
class StoreCredential:
    id: UUID
    store_id: UUID
    key_hash: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    revoked_at: datetime | None = None

    @classmethod
    def create(
        cls,
        store_id: UUID,
        key_hash: str,
    ) -> "StoreCredential":
        return cls(
            id=uuid4(),
            store_id=store_id,
            key_hash=key_hash,
        )

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
