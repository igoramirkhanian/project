from uuid import UUID, uuid4

from application.bonus_ledger_repository import BonusLedgerRepository
from application.client_bonus_balance_repository import (
    ClientBonusBalanceRepository,
)
from application.purchase_balances_repository import PurchaseBalancesRepository
from domain.bonus_ledger_entry import BonusLedgerEntry
from domain.bonus_operation_type import BonusOperationType
from domain.client_bonus_balance import ClientBonusBalance


class InitializeBonusLedgerUseCase:
    def __init__(
        self,
        ledger_repository: BonusLedgerRepository,
        purchase_balances_repository: PurchaseBalancesRepository,
        client_bonus_balance_repository: ClientBonusBalanceRepository,
    ) -> None:
        self.ledger_repository = ledger_repository
        self.purchase_balances_repository = purchase_balances_repository
        self.client_bonus_balance_repository = client_bonus_balance_repository

    def execute(self, store_id: UUID) -> bool:
        if self.ledger_repository.is_store_initialized(store_id):
            return False

        balances = self.purchase_balances_repository.get_balances_by_store(store_id)

        calculation_id = uuid4()

        entries = [
            BonusLedgerEntry.create(
                calculation_id=calculation_id,
                store_id=store_id,
                client_id=client_id,
                bonus_delta=balance,
                operation_type=BonusOperationType.OPENING_BALANCE,
            )
            for client_id, balance in balances.items()
        ]

        projections = [
            ClientBonusBalance(
                store_id=store_id,
                client_id=client_id,
                balance=balance,
            )
            for client_id, balance in balances.items()
        ]

        self.ledger_repository.save_many(entries)
        self.client_bonus_balance_repository.save_many(projections)
        self.ledger_repository.mark_store_initialized(store_id)

        return True
