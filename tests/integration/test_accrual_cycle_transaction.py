from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from application.add_purchases_use_case import AddPurchasesUseCase
from application.apply_accruals_use_case import ApplyAccrualsUseCase
from application.initialize_bonus_ledger_use_case import (
    InitializeBonusLedgerUseCase,
)
from application.record_bonus_calculation_use_case import (
    RecordBonusCalculationUseCase,
)
from application.run_accrual_cycle_use_case import RunAccrualCycleUseCase
from config import MAX_PERCENTAGE
from domain.purchase import Purchase
from infrastructure.sqlite_bonus_calculation_repository import (
    SQLiteBonusCalculationRepository,
)
from infrastructure.sqlite_bonus_ledger_repository import (
    SQLiteBonusLedgerRepository,
)
from infrastructure.sqlite_client_bonus_balance_repository import (
    SQLiteClientBonusBalanceRepository,
)
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


class FakeRecastService:

    def execute(self, purchases: list[Purchase]) -> list[Purchase]:
        return [replace(purchase, value=Decimal("5.00")) for purchase in purchases]


class FailingApplyAccruals:

    def __init__(self, apply_accruals):
        self.apply_accruals = apply_accruals

    def execute(
        self,
        calculated_purchases: list[Purchase],
    ) -> list[Purchase]:
        self.apply_accruals.execute(calculated_purchases)
        raise RuntimeError("Failure after updating accruals")


def test_rolls_back_new_purchase_and_accrual_updates(tmp_path):
    database_path = tmp_path / "recast.db"

    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    ledger_repository = SQLiteBonusLedgerRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    projection_repository = SQLiteClientBonusBalanceRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    calculation_repository = SQLiteBonusCalculationRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    record_bonus_calculation = RecordBonusCalculationUseCase(
        ledger_repository=ledger_repository,
        client_bonus_balance_repository=projection_repository,
    )

    store_id = uuid4()
    client_id = uuid4()

    old_purchases = [
        Purchase.create(
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(3)
    ]

    repository.add_new(old_purchases)

    original_first_purchase = replace(
        old_purchases[0],
        accrued_amount=Decimal("2.00"),
    )
    repository.update_accruals([original_first_purchase])

    new_purchase = Purchase.create(
        client_id=client_id,
        store_id=store_id,
        value=Decimal("100.00"),
    )

    apply_accruals = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    run_cycle = RunAccrualCycleUseCase(
        repository=repository,
        recast_service=FakeRecastService(),
        apply_accruals=FailingApplyAccruals(apply_accruals),
    )

    initialize_bonus_ledger = InitializeBonusLedgerUseCase(
        ledger_repository=ledger_repository,
        purchase_balances_repository=repository,
        client_bonus_balance_repository=projection_repository,
    )

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=AddPurchasesUseCase(repository),
        run_accrual_cycle=run_cycle,
        unit_of_work=unit_of_work,
        initialize_bonus_ledger=initialize_bonus_ledger,
        purchase_balances_repository=repository,
        record_bonus_calculation=record_bonus_calculation,
        bonus_calculation_repository=calculation_repository,
    )

    with pytest.raises(
        RuntimeError,
        match="Failure after updating accruals",
    ):
        use_case.execute(
            store_id=store_id,
            purchases=[new_purchase],
            idempotency_key="failed-calculation",
        )

    purchases_after_rollback = repository.get_by_store(store_id)

    assert len(purchases_after_rollback) == 3

    purchases_by_id = {purchase.id: purchase for purchase in purchases_after_rollback}

    assert new_purchase.id not in purchases_by_id

    assert purchases_by_id[old_purchases[0].id].accrued_amount == Decimal("2.00")

    assert purchases_by_id[old_purchases[1].id].accrued_amount == Decimal("0.00")

    assert purchases_by_id[old_purchases[2].id].accrued_amount == Decimal("0.00")

    assert ledger_repository.get_by_store(store_id) == []
    assert projection_repository.get_by_store(store_id) == []
    assert not ledger_repository.is_store_initialized(store_id)
    assert (
        calculation_repository.get_by_idempotency_key(
            store_id,
            "failed-calculation",
        )
        is None
    )
