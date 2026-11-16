from typing import Protocol
from uuid import UUID

from domain.purchase import Purchase


class AddPurchases(Protocol):

    def execute(self, purchases: list[Purchase]) -> int: ...


class RunAccrualCycle(Protocol):

    def execute(self, store_id: UUID) -> list[Purchase]: ...


class AddPurchasesAndRunAccrualCycleUseCase:

    def __init__(
        self,
        add_purchases: AddPurchases,
        run_accrual_cycle: RunAccrualCycle,
    ):
        self.add_purchases = add_purchases
        self.run_accrual_cycle = run_accrual_cycle

    def execute(
        self,
        store_id: UUID,
        purchases: list[Purchase],
    ) -> list[Purchase]:

        new_count = self.add_purchases.execute(purchases)

        if new_count == 0:
            return []

        return self.run_accrual_cycle.execute(store_id)
