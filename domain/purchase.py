from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Purchase:
    id: UUID
    client_id: UUID
    store_id: UUID
    value: Decimal

    @classmethod
    def create(
        cls,
        client_id: UUID,
        store_id: UUID,
        value: Decimal,
    ) -> "Purchase":
        return cls(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=value,
        )
