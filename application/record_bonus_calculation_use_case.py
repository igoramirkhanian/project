from decimal import Decimal, localcontext
from uuid import UUID

from application.bonus_ledger_repository import BonusLedgerRepository
from application.client_bonus_balance_repository import (
    ClientBonusBalanceRepository,
)
from domain.bonus_ledger_entry import BonusLedgerEntry
from domain.bonus_operation_type import BonusOperationType
from domain.client_bonus_balance import ClientBonusBalance


class RecordBonusCalculationUseCase:
    def __init__(
        self,
        ledger_repository: BonusLedgerRepository,
        client_bonus_balance_repository: ClientBonusBalanceRepository,
    ) -> None:
        self.ledger_repository = ledger_repository
        self.client_bonus_balance_repository = client_bonus_balance_repository

    @staticmethod
    def _required_precision(
        old_balance: Decimal,
        new_balance: Decimal,
    ) -> int:
        precision = 28

        for balance in (old_balance, new_balance):
            if not balance.is_finite():
                raise ValueError("Balances must be finite")

            exponent = balance.as_tuple().exponent

            if not isinstance(exponent, int):
                raise TypeError("Balance exponent must be an integer")

            precision = max(
                precision,
                len(balance.as_tuple().digits) + abs(exponent) + 2,
            )

        return precision

    def execute(
        self,
        store_id: UUID,
        calculation_id: UUID,
        old_balances: dict[UUID, Decimal],
        new_balances: dict[UUID, Decimal],
    ) -> None:
        client_ids = old_balances.keys() | new_balances.keys()

        entries = []
        projections = []

        for client_id in client_ids:
            old_balance = old_balances.get(client_id, Decimal(0))
            new_balance = new_balances.get(client_id, Decimal(0))

            with localcontext() as context:
                context.prec = self._required_precision(
                    old_balance,
                    new_balance,
                )
                bonus_delta = new_balance - old_balance

            if bonus_delta != Decimal(0):
                entries.append(
                    BonusLedgerEntry.create(
                        calculation_id=calculation_id,
                        store_id=store_id,
                        client_id=client_id,
                        bonus_delta=bonus_delta,
                        operation_type=BonusOperationType.RECALCULATION,
                    )
                )

            projections.append(
                ClientBonusBalance(
                    store_id=store_id,
                    client_id=client_id,
                    balance=new_balance,
                )
            )

        self.ledger_repository.save_many(entries)
        self.client_bonus_balance_repository.save_many(projections)
