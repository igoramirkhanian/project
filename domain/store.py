from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from domain.store_status import StoreStatus


@dataclass(frozen=True)
class Store:
    id: UUID
    name: str = ""
    email: str | None = None
    phone: str | None = None
    status: StoreStatus = StoreStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        name: str = "",
        email: str | None = None,
        phone: str | None = None,
    ) -> "Store":
        return cls(
            id=uuid4(),
            name=name,
            email=email,
            phone=phone,
        )
