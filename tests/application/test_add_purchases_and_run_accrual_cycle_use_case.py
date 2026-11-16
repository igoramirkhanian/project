from decimal import Decimal
from uuid import UUID, uuid4

from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from domain.purchase import Purchase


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

    def execute(self, store_id: UUID) -> list[Purchase]:
        self.received_store_id = store_id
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

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases,
        run_cycle,
    )

    result = use_case.execute(store_id, purchases)

    assert add_purchases.received is purchases
    assert run_cycle.received_store_id == store_id
    assert result == []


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

    use_case = AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases,
        run_cycle,
    )

    result = use_case.execute(store_id, purchases)

    assert add_purchases.received is purchases
    assert run_cycle.received_store_id is None
    assert result == []
