import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4


@dataclass(frozen=True)
class BonusCalculation:
    id: UUID
    store_id: UUID
    idempotency_key: str | None
    request_hash: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id must be a UUID")  # noqa: TRY004

        if not isinstance(self.store_id, UUID):
            raise ValueError("store_id must be a UUID")  # noqa: TRY004

        if self.idempotency_key is not None and not isinstance(
            self.idempotency_key, str
        ):
            raise ValueError("idempotency_key must be a string or None")

        if not isinstance(self.request_hash, str) or not re.fullmatch(
            r"[0-9a-fA-F]{64}", self.request_hash
        ):
            raise ValueError("request_hash must contain 64 hexadecimal characters")

    @classmethod
    def create(
        cls,
        store_id: UUID,
        idempotency_key: str | None,
        request_hash: str,
    ) -> "BonusCalculation":
        return cls(
            id=uuid4(),
            store_id=store_id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
        )
