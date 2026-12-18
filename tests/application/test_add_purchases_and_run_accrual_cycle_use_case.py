from contextlib import contextmanager
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from domain.purchase import Purchase


class FakeUnitOfWork:

    def __init__(self):
        self.transaction_started = False
        self.transaction_committed = False
        self.transaction_rolled_back = False

    @property
    def connection(self) -> object | None:
        return None

    @contextmanager
    def transaction(self):
        self.transaction_started = True

        try:
            yield
            self.transaction_committed = True
        except BaseException:
            self.transaction_rolled_back = True
            raise


class FakeAddPurchases:

    def __init__(self, new_count: int):
        self.new_count = new_count
        self.received: list[Purchase] | None = None

    def execute(self, purchases: list[Purchase]) -> int:
        self.received = purchases
        return self.new_count


class FakeRunAccrualCycle:

    def __init__(self):
        self.received_store_id: UUID | None = None
        self.should_raise = False

    def execute(self, store_id: UUID) -> list[Purchase]:
        self.received_store_id = store_id

        if self.should_raise:
            raise ValueError("Calculation failed")

        return []


def test_runs_cycle_when_new_purchases_were_added():
    store_id = uuid4()
    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
    ]

    add_purchases = FakeAddPurchases(new_count=2)
    run_cycle = FakeRunAccrualCycle()
    uow = FakeUnitOfWork()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases,
        run_cycle,
        uow,
    )

    result = use_case.execute(store_id, purchases)

    assert add_purchases.received is purchases
    assert run_cycle.received_store_id == store_id
    assert result == []
    assert uow.transaction_started
    assert uow.transaction_committed
    assert not uow.transaction_rolled_back


def test_skips_cycle_when_no_new_purchases_were_added():
    store_id = uuid4()
    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
    ]

    add_purchases = FakeAddPurchases(new_count=0)
    run_cycle = FakeRunAccrualCycle()
    uow = FakeUnitOfWork()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases,
        run_cycle,
        uow,
    )

    result = use_case.execute(store_id, purchases)

    assert add_purchases.received is purchases
    assert run_cycle.received_store_id is None
    assert result == []
    assert uow.transaction_started
    assert uow.transaction_committed
    assert not uow.transaction_rolled_back


def test_rolls_back_when_accrual_cycle_fails():
    store_id = uuid4()
    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
    ]

    add_purchases = FakeAddPurchases(new_count=1)
    run_cycle = FakeRunAccrualCycle()
    run_cycle.should_raise = True
    uow = FakeUnitOfWork()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases,
        run_cycle,
        uow,
    )

    with pytest.raises(ValueError, match="Calculation failed"):
        use_case.execute(store_id, purchases)

    assert uow.transaction_started
    assert not uow.transaction_committed
    assert uow.transaction_rolled_back


def test_rejects_idempotency_key_without_bonus_calculation_dependencies():
    store_id = uuid4()
    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=1),
        run_accrual_cycle=FakeRunAccrualCycle(),
        unit_of_work=FakeUnitOfWork(),
    )

    with pytest.raises(
        RuntimeError,
        match="^Idempotency requires bonus calculation dependencies$",
    ):
        use_case.execute(
            store_id=store_id,
            purchases=[],
            idempotency_key="request-1",
        )


def test_initializes_bonus_ledger_before_adding_purchases():
    from unittest.mock import Mock

    store_id = uuid4()
    initialize_bonus_ledger = Mock()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=0),
        run_accrual_cycle=FakeRunAccrualCycle(),
        unit_of_work=FakeUnitOfWork(),
        initialize_bonus_ledger=initialize_bonus_ledger,
    )

    use_case.execute(store_id, [])

    initialize_bonus_ledger.execute.assert_called_once_with(store_id)


def test_falls_back_to_regular_cycle_when_purchase_balances_repository_is_missing():
    from unittest.mock import Mock

    store_id = uuid4()
    run_cycle = FakeRunAccrualCycle()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=1),
        run_accrual_cycle=run_cycle,
        unit_of_work=FakeUnitOfWork(),
        purchase_balances_repository=None,
        record_bonus_calculation=Mock(),
        bonus_calculation_repository=Mock(),
    )

    result = use_case.execute(store_id, [])

    assert run_cycle.received_store_id == store_id
    assert result == []


def test_falls_back_to_regular_cycle_when_bonus_calculation_repository_is_missing():
    from unittest.mock import Mock

    store_id = uuid4()
    run_cycle = FakeRunAccrualCycle()

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=1),
        run_accrual_cycle=run_cycle,
        unit_of_work=FakeUnitOfWork(),
        purchase_balances_repository=Mock(),
        record_bonus_calculation=Mock(),
        bonus_calculation_repository=None,
    )

    result = use_case.execute(store_id, [])

    assert run_cycle.received_store_id == store_id
    assert result == []


def test_raises_conflict_when_idempotency_key_is_reused_with_different_request():
    from unittest.mock import Mock

    from application.idempotency_conflict_error import IdempotencyConflictError
    from domain.bonus_calculation import BonusCalculation

    store_id = uuid4()
    idempotency_key = "request-1"

    existing_calculation = BonusCalculation.create(
        store_id=store_id,
        idempotency_key=idempotency_key,
        request_hash="0" * 64,
    )

    bonus_calculation_repository = Mock()
    bonus_calculation_repository.get_by_idempotency_key.return_value = (
        existing_calculation
    )

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=1),
        run_accrual_cycle=FakeRunAccrualCycle(),
        unit_of_work=FakeUnitOfWork(),
        purchase_balances_repository=Mock(),
        record_bonus_calculation=Mock(),
        bonus_calculation_repository=bonus_calculation_repository,
    )

    with pytest.raises(
        IdempotencyConflictError,
        match="Idempotency key was already used with different request data",
    ):
        use_case.execute(
            store_id=store_id,
            purchases=[],
            idempotency_key=idempotency_key,
        )


def test_uses_store_id_when_reading_old_and_new_balances():
    from unittest.mock import Mock, call

    store_id = uuid4()
    purchase_balances_repository = Mock()
    purchase_balances_repository.get_balances_by_store.return_value = {}

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=FakeAddPurchases(new_count=1),
        run_accrual_cycle=FakeRunAccrualCycle(),
        unit_of_work=FakeUnitOfWork(),
        purchase_balances_repository=purchase_balances_repository,
        record_bonus_calculation=Mock(),
        bonus_calculation_repository=Mock(),
    )

    use_case.execute(store_id, [])

    assert purchase_balances_repository.get_balances_by_store.call_args_list == [
        call(store_id),
        call(store_id),
    ]
