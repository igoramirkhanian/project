from decimal import Decimal
from typing import Protocol
from uuid import UUID


class PurchaseBalancesRepository(Protocol):
    def get_balances_by_store(
        self,
        store_id: UUID,
    ) -> dict[UUID, Decimal]: ...
