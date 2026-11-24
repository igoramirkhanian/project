from contextlib import closing
from decimal import Decimal
from uuid import uuid4

from application.add_purchases_use_case import AddPurchasesUseCase
from domain.purchase import Purchase


class FakePurchaseRepository:

    def __init__(self):
        self.received_purchases = None

    def add_new(self, purchases):
        self.received_purchases = purchases
        return len(purchases)


def test_use_case_passes_purchases_to_repository():
    repository = FakePurchaseRepository()
    use_case = AddPurchasesUseCase(repository)

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=uuid4(),
            value=Decimal("100.00"),
        ),
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=uuid4(),
            value=Decimal("200.00"),
        ),
    ]

    result = use_case.execute(purchases)

    assert repository.received_purchases is purchases
    assert result == 2


def test_use_case_saves_only_new_purchases_in_sqlite(tmp_path):
    import sqlite3

    from infrastructure.sqlite_purchase_repository import (
        SQLitePurchaseRepository,
    )

    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)
    use_case = AddPurchasesUseCase(repository)

    existing_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    new_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("200.00"),
    )

    first_result = use_case.execute([existing_purchase])

    second_result = use_case.execute(
        [
            existing_purchase,
            new_purchase,
        ]
    )

    with closing(sqlite3.connect(database_path)) as connection, connection:
        rows = connection.execute("SELECT id FROM purchases").fetchall()

    saved_ids = {row[0] for row in rows}

    assert first_result == 1
    assert second_result == 1

    assert saved_ids == {
        str(existing_purchase.id),
        str(new_purchase.id),
    }


def test_use_case_returns_zero_when_all_purchases_already_exist(tmp_path):
    from infrastructure.sqlite_purchase_repository import (
        SQLitePurchaseRepository,
    )

    repository = SQLitePurchaseRepository(tmp_path / "test.db")
    use_case = AddPurchasesUseCase(repository)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    use_case.execute([purchase])

    result = use_case.execute([purchase])

    assert result == 0
