from typing import Protocol
from uuid import UUID

from application.bonus_calculation_repository import (
    BonusCalculationRepository,
)
from application.idempotency_conflict_error import IdempotencyConflictError
from application.initialize_bonus_ledger_use_case import (
    InitializeBonusLedgerUseCase,
)
from application.purchase_balances_repository import (
    PurchaseBalancesRepository,
)
from application.purchase_request_hasher import (
    create_purchase_request_hash,
)
from application.record_bonus_calculation_use_case import (
    RecordBonusCalculationUseCase,
)
from application.unit_of_work import UnitOfWork
from domain.bonus_calculation import BonusCalculation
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
        initialize_bonus_ledger: InitializeBonusLedgerUseCase | None = None,
        purchase_balances_repository: PurchaseBalancesRepository | None = None,
        record_bonus_calculation: RecordBonusCalculationUseCase | None = None,
        bonus_calculation_repository: BonusCalculationRepository | None = None,
    ) -> None:
        self.add_purchases = add_purchases
        self.run_accrual_cycle = run_accrual_cycle
        self.unit_of_work = unit_of_work
        self.initialize_bonus_ledger = initialize_bonus_ledger
        self.purchase_balances_repository = purchase_balances_repository
        self.record_bonus_calculation = record_bonus_calculation
        self.bonus_calculation_repository = bonus_calculation_repository

    def _get_tracking_context(
        self,
        purchases: list[Purchase],
    ) -> (
        tuple[
            BonusCalculationRepository,
            PurchaseBalancesRepository,
            RecordBonusCalculationUseCase,
            str,
        ]
        | None
    ):
        bonus_calculation_repository = self.bonus_calculation_repository
        purchase_balances_repository = self.purchase_balances_repository
        record_bonus_calculation = self.record_bonus_calculation

        if (
            bonus_calculation_repository is None
            or purchase_balances_repository is None
            or record_bonus_calculation is None
        ):
            return None

        request_hash = create_purchase_request_hash(purchases)

        return (
            bonus_calculation_repository,
            purchase_balances_repository,
            record_bonus_calculation,
            request_hash,
        )

    def execute(
        self,
        store_id: UUID,
        purchases: list[Purchase],
        idempotency_key: str | None = None,
    ) -> list[Purchase]:
        tracking_context = self._get_tracking_context(purchases)

        if idempotency_key is not None and tracking_context is None:
            raise RuntimeError("Idempotency requires bonus calculation dependencies")

        with self.unit_of_work.transaction():
            if tracking_context is not None:
                (
                    bonus_calculation_repository,
                    _,
                    _,
                    request_hash,
                ) = tracking_context

                if idempotency_key is not None:
                    existing = bonus_calculation_repository.get_by_idempotency_key(
                        store_id,
                        idempotency_key,
                    )

                    if existing is not None:
                        if existing.request_hash != request_hash:
                            raise IdempotencyConflictError(
                                "Idempotency key was already used "
                                "with different request data"
                            )

                        return []

            if self.initialize_bonus_ledger is not None:
                self.initialize_bonus_ledger.execute(store_id)

            new_count = self.add_purchases.execute(purchases)

            if tracking_context is None:
                if new_count == 0:
                    return []

                return self.run_accrual_cycle.execute(store_id)

            (
                bonus_calculation_repository,
                purchase_balances_repository,
                record_bonus_calculation,
                request_hash,
            ) = tracking_context

            if new_count == 0:
                calculation = BonusCalculation.create(
                    store_id=store_id,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                )
                bonus_calculation_repository.save(calculation)
                return []

            old_balances = purchase_balances_repository.get_balances_by_store(store_id)

            result = self.run_accrual_cycle.execute(store_id)

            new_balances = purchase_balances_repository.get_balances_by_store(store_id)

            calculation = BonusCalculation.create(
                store_id=store_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
            )

            record_bonus_calculation.execute(
                store_id=store_id,
                calculation_id=calculation.id,
                old_balances=old_balances,
                new_balances=new_balances,
            )

            bonus_calculation_repository.save(calculation)

            return result
