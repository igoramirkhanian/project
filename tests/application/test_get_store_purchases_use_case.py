from decimal import Decimal
from uuid import uuid4

from application.get_store_purchases_use_case import (
    GetStorePurchasesUseCase,
)
from domain.purchase import Purchase
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)


class FakePurchaseRepository:

    def __init__(self):
        self.store_id = None
        self.purchases = []

    def get_by_store(self, store_id):
        self.store_id = store_id
        return self.purchases


def test_get_store_purchases_use_case_calls_repository():
    repository = FakePurchaseRepository()
    use_case = GetStorePurchasesUseCase(repository)

    store_id = uuid4()
    expected_purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
    ]

    repository.purchases = expected_purchases

    result = use_case.execute(store_id)

    assert repository.store_id == store_id
    assert result is expected_purchases


def test_get_store_purchases_use_case_with_sqlite(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)
    use_case = GetStorePurchasesUseCase(repository)

    store_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(3)
    ]

    repository.add_new(purchases)

    result = use_case.execute(store_id)

    assert result == purchases
