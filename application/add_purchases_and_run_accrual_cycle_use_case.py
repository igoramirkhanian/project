from typing import Protocol
from uuid import UUID

from application.unit_of_work import UnitOfWork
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
        unit_of_work: UnitOfWork,
    ):
        self.add_purchases = add_purchases
        self.run_accrual_cycle = run_accrual_cycle
        self.unit_of_work = unit_of_work

    def execute(
        self,
        store_id: UUID,
        purchases: list[Purchase],
    ) -> list[Purchase]:

        with self.unit_of_work.transaction():
            new_count = self.add_purchases.execute(purchases)

            if new_count == 0:
                return []

            return self.run_accrual_cycle.execute(store_id)
