from decimal import Decimal
from uuid import uuid4

from application.apply_accruals_use_case import ApplyAccrualsUseCase
from config import MAX_PERCENTAGE
from domain.purchase import Purchase
from domain.purchase_status import PurchaseStatus


class FakePurchaseRepository:

    def __init__(self, purchases):
        self.purchases = purchases
        self.updated = []

    def get_by_ids(self, ids):
        return [purchase for purchase in self.purchases if purchase.id in ids]

    def update_accruals(self, purchases):
        self.updated = purchases


def test_apply_accruals_replaces_existing_amount():

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
        accrued_amount=Decimal("10.00"),
    )

    calculated = Purchase(
        id=purchase.id,
        client_id=purchase.client_id,
        store_id=purchase.store_id,
        value=Decimal("15.00"),
    )

    repository = FakePurchaseRepository([purchase])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute([calculated])

    assert result[0].accrued_amount == Decimal("15.00")
    assert result[0].value == Decimal("100.00")
    assert result[0].status == PurchaseStatus.ACTIVE


def test_apply_accruals_can_reduce_existing_amount():

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
        accrued_amount=Decimal("20.00"),
    )

    calculated = Purchase(
        id=purchase.id,
        client_id=purchase.client_id,
        store_id=purchase.store_id,
        value=Decimal("15.00"),
    )

    repository = FakePurchaseRepository([purchase])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute([calculated])

    assert result[0].accrued_amount == Decimal("15.00")
    assert result[0].status == PurchaseStatus.ACTIVE


def test_apply_accruals_does_not_exceed_25_percent():

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
        accrued_amount=Decimal("20.00"),
    )

    calculated = Purchase(
        id=purchase.id,
        client_id=purchase.client_id,
        store_id=purchase.store_id,
        value=Decimal("30.00"),
    )

    repository = FakePurchaseRepository([purchase])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute([calculated])

    assert result[0].accrued_amount == Decimal("25.00")
    assert result[0].status == PurchaseStatus.COMPLETED


def test_apply_accruals_marks_purchase_completed_at_limit():

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
        accrued_amount=Decimal("20.00"),
    )

    calculated = Purchase(
        id=purchase.id,
        client_id=purchase.client_id,
        store_id=purchase.store_id,
        value=Decimal("25.00"),
    )

    repository = FakePurchaseRepository([purchase])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute([calculated])

    assert result[0].accrued_amount == Decimal("25.00")
    assert result[0].status == PurchaseStatus.COMPLETED
    assert repository.updated == result


def test_apply_accruals_recalculates_completed_purchase():

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
        accrued_amount=Decimal("25.00"),
        status=PurchaseStatus.COMPLETED,
    )

    calculated = Purchase(
        id=purchase.id,
        client_id=purchase.client_id,
        store_id=purchase.store_id,
        value=Decimal("15.00"),
    )

    repository = FakePurchaseRepository([purchase])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute([calculated])

    assert result[0].accrued_amount == Decimal("15.00")
    assert result[0].status == PurchaseStatus.ACTIVE


def test_apply_accruals_continues_after_missing_purchase():

    first = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    missing = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    last = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    calculated = [
        Purchase(
            id=purchase.id,
            client_id=purchase.client_id,
            store_id=purchase.store_id,
            value=Decimal("5.00"),
        )
        for purchase in [first, missing, last]
    ]

    repository = FakePurchaseRepository([first, last])
    use_case = ApplyAccrualsUseCase(repository, MAX_PERCENTAGE)

    result = use_case.execute(calculated)

    assert [purchase.id for purchase in result] == [
        first.id,
        last.id,
    ]
    assert len(repository.updated) == 2
