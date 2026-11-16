from decimal import Decimal
from uuid import uuid4

from application.run_accrual_cycle_use_case import (
    RunAccrualCycleUseCase,
)
from domain.purchase import Purchase
from domain.purchase_status import PurchaseStatus


class FakeRepository:

    def __init__(self, purchases):
        self.purchases = purchases

    def get_by_store(self, store_id):
        return [
            purchase for purchase in self.purchases if purchase.store_id == store_id
        ]


class FakeRecastService:

    def __init__(self):
        self.received = None

    def execute(self, purchases):
        self.received = purchases
        return purchases


class FakeApplyAccruals:

    def __init__(self):
        self.received = None

    def execute(self, calculated_purchases):
        self.received = calculated_purchases
        return calculated_purchases


def create_purchase(store_id, status=PurchaseStatus.ACTIVE):
    return Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=store_id,
        value=Decimal("100.00"),
        status=status,
    )


def create_use_case(purchases):
    repository = FakeRepository(purchases)
    recast_service = FakeRecastService()
    apply_accruals = FakeApplyAccruals()

    use_case = RunAccrualCycleUseCase(
        repository,
        recast_service,
        apply_accruals,
    )

    return use_case, recast_service, apply_accruals


def test_run_accrual_cycle_coordinates_components():

    store_id = uuid4()
    purchases = [create_purchase(store_id) for _ in range(4)]

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == purchases
    assert recast_service.received == purchases
    assert apply_accruals.received == purchases


def test_run_accrual_cycle_includes_completed_purchases():

    store_id = uuid4()

    purchases = [create_purchase(store_id, PurchaseStatus.COMPLETED) for _ in range(3)]
    purchases.append(create_purchase(store_id))

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == purchases
    assert recast_service.received == purchases
    assert apply_accruals.received == purchases


def test_run_accrual_cycle_skips_store_with_three_purchases():

    store_id = uuid4()
    purchases = [create_purchase(store_id) for _ in range(3)]

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == []
    assert recast_service.received is None
    assert apply_accruals.received is None


def test_run_accrual_cycle_skips_empty_store():

    store_id = uuid4()

    use_case, recast_service, apply_accruals = create_use_case([])

    result = use_case.execute(store_id)

    assert result == []
    assert recast_service.received is None
    assert apply_accruals.received is None


def test_run_accrual_cycle_uses_all_purchases_regardless_of_status():

    store_id = uuid4()

    purchases = [create_purchase(store_id, PurchaseStatus.COMPLETED) for _ in range(3)]
    purchases.append(create_purchase(store_id, PurchaseStatus.ACTIVE))

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == purchases
    assert recast_service.received == purchases
    assert apply_accruals.received == purchases


def test_run_accrual_cycle_stops_when_total_purchases_are_three():

    store_id = uuid4()
    purchases = [create_purchase(store_id) for _ in range(4)]

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    use_case.repository.get_by_store = lambda store_id: purchases[:3]

    result = use_case.execute(store_id)

    assert result == []
    assert recast_service.received is None
    assert apply_accruals.received is None


def test_run_accrual_cycle_includes_completed_purchase_in_calculation():

    store_id = uuid4()

    purchases = [create_purchase(store_id) for _ in range(3)]
    purchases.append(create_purchase(store_id, PurchaseStatus.COMPLETED))

    use_case, recast_service, apply_accruals = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == purchases
    assert recast_service.received == purchases
    assert apply_accruals.received == purchases
