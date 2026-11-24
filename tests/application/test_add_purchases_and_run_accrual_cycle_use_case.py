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
