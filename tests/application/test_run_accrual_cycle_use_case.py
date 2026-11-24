from decimal import Decimal
from uuid import uuid4

from application.run_accrual_cycle_use_case import RunAccrualCycleUseCase
from domain.purchase import Purchase
from domain.purchase_status import PurchaseStatus


class FakeRepository:
    def __init__(self, purchases):
        self.purchases = purchases
        self.requested_store_id = None

    def get_by_store(self, store_id):
        self.requested_store_id = store_id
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

    return use_case, repository, recast_service, apply_accruals


def test_run_accrual_cycle_includes_active_and_completed_purchases():
    store_id = uuid4()
    active = [create_purchase(store_id) for _ in range(4)]
    completed = [create_purchase(store_id, PurchaseStatus.COMPLETED) for _ in range(3)]
    purchases = active + completed

    use_case, repository, recast, apply = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert repository.requested_store_id == store_id
    assert result == purchases
    assert recast.received == purchases
    assert apply.received == purchases


def test_run_accrual_cycle_skips_when_total_purchases_are_three_or_fewer():
    store_id = uuid4()
    purchases = [
        create_purchase(store_id),
        create_purchase(store_id),
        create_purchase(store_id, PurchaseStatus.COMPLETED),
    ]

    use_case, _, recast, apply = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == []
    assert recast.received is None
    assert apply.received is None


def test_run_accrual_cycle_skips_empty_store():
    store_id = uuid4()

    use_case, _, recast, apply = create_use_case([])

    result = use_case.execute(store_id)

    assert result == []
    assert recast.received is None
    assert apply.received is None


def test_run_accrual_cycle_does_not_use_other_store_purchases():
    store_id = uuid4()
    other_store_id = uuid4()

    purchases = [create_purchase(other_store_id) for _ in range(5)]

    use_case, _, recast, apply = create_use_case(purchases)

    result = use_case.execute(store_id)

    assert result == []
    assert recast.received is None
    assert apply.received is None
