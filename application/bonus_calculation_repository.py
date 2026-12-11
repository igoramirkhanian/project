from typing import Protocol
from uuid import UUID

from domain.bonus_calculation import BonusCalculation


class BonusCalculationRepository(Protocol):
    def get_by_idempotency_key(
        self,
        store_id: UUID,
        idempotency_key: str,
    ) -> BonusCalculation | None: ...

    def save(self, calculation: BonusCalculation) -> None: ...
