from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from domain.purchase_status import PurchaseStatus


@dataclass(frozen=True)
class Purchase:
    id: UUID
    client_id: UUID
    store_id: UUID
    value: Decimal
    accrued_amount: Decimal = Decimal("0.00")
    status: PurchaseStatus = PurchaseStatus.ACTIVE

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
