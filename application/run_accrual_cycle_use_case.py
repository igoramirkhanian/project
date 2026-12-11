from typing import Protocol
from uuid import UUID

from application.purchase_repository import ActiveStorePurchasesRepository
from domain.purchase import Purchase


class Recast(Protocol):
    def execute(self, purchases: list[Purchase]) -> list[Purchase]: ...


class ApplyAccruals(Protocol):
    def execute(
        self,
        calculated_purchases: list[Purchase],
    ) -> list[Purchase]: ...


class RunAccrualCycleUseCase:
    def __init__(
        self,
        repository: ActiveStorePurchasesRepository,
        recast_service: Recast,
        apply_accruals: ApplyAccruals,
    ):
        self.repository = repository
        self.recast_service = recast_service
        self.apply_accruals = apply_accruals

    def execute(self, store_id: UUID) -> list[Purchase]:
        purchases = self.repository.get_active_by_store(store_id)

        if not purchases:
            return []

        calculated_purchases = self.recast_service.execute(purchases)

        return self.apply_accruals.execute(calculated_purchases)
