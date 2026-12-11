from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from domain.bonus_operation_type import BonusOperationType


@dataclass(frozen=True)
class BonusLedgerEntry:
    id: UUID
    calculation_id: UUID
    store_id: UUID
    client_id: UUID
    bonus_delta: Decimal
    operation_type: BonusOperationType
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        calculation_id: UUID,
        store_id: UUID,
        client_id: UUID,
        bonus_delta: Decimal,
        operation_type: BonusOperationType,
    ) -> "BonusLedgerEntry":
        return cls(
            id=uuid4(),
            calculation_id=calculation_id,
            store_id=store_id,
            client_id=client_id,
            bonus_delta=bonus_delta,
            operation_type=operation_type,
        )
