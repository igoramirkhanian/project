from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class ClientBonusBalance:
    store_id: UUID
    client_id: UUID
    balance: Decimal
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not isinstance(self.store_id, UUID):
            raise ValueError("store_id must be a UUID")  # noqa: TRY004

        if not isinstance(self.client_id, UUID):
            raise ValueError("client_id must be a UUID")  # noqa: TRY004

        if not isinstance(self.balance, Decimal):
            raise ValueError("balance must be a Decimal")  # noqa: TRY004

        if not self.balance.is_finite():
            raise ValueError("balance must be finite")

        if self.balance < Decimal(0):
            raise ValueError("balance cannot be negative")
