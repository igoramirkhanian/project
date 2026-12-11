from contextlib import closing
from decimal import Decimal
from uuid import uuid4

from domain.purchase import Purchase
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)


def test_get_balances_by_store_sums_client_accruals(tmp_path):
    repository = SQLitePurchaseRepository(tmp_path / "balances.db")
    store_id = uuid4()
    first_client = uuid4()
    second_client = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=first_client,
            store_id=store_id,
            value=Decimal(100),
            accrued_amount=Decimal("10.25"),
        ),
        Purchase(
            id=uuid4(),
            client_id=first_client,
            store_id=store_id,
            value=Decimal(100),
            accrued_amount=Decimal("20.50"),
        ),
        Purchase(
            id=uuid4(),
            client_id=second_client,
            store_id=store_id,
            value=Decimal(100),
            accrued_amount=Decimal("7.75"),
        ),
    ]
    repository.add_new(purchases)
    repository.update_accruals(purchases)

    assert repository.get_balances_by_store(store_id) == {
        first_client: Decimal("30.75"),
        second_client: Decimal("7.75"),
    }


def test_get_balances_by_store_does_not_include_other_stores(tmp_path):
    repository = SQLitePurchaseRepository(tmp_path / "balances.db")
    first_store = uuid4()
    second_store = uuid4()
    client_id = uuid4()

    first_purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=first_store,
        value=Decimal(100),
        accrued_amount=Decimal(15),
    )
    second_purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=second_store,
        value=Decimal(100),
        accrued_amount=Decimal(90),
    )
    repository.add_new([first_purchase, second_purchase])
    repository.update_accruals([first_purchase, second_purchase])

    assert repository.get_balances_by_store(first_store) == {
        client_id: Decimal(15),
    }


def test_get_balances_by_store_preserves_decimal_precision(tmp_path):
    repository = SQLitePurchaseRepository(tmp_path / "balances.db")
    store_id = uuid4()
    client_id = uuid4()
    amount = Decimal("12345678901234567890.12345678901234567890")

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal(99999999999999999999),
        accrued_amount=amount,
    )
    repository.add_new([purchase])
    repository.update_accruals([purchase])

    assert repository.get_balances_by_store(store_id) == {
        client_id: amount,
    }


def test_get_balances_by_store_includes_completed_purchases(tmp_path):
    from domain.purchase_status import PurchaseStatus

    repository = SQLitePurchaseRepository(tmp_path / "balances.db")
    store_id = uuid4()
    client_id = uuid4()

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal(100),
        accrued_amount=Decimal(25),
        status=PurchaseStatus.COMPLETED,
    )
    repository.add_new([purchase])
    repository.update_accruals([purchase])

    assert repository.get_balances_by_store(store_id) == {
        client_id: Decimal(25),
    }


def test_get_balances_by_store_returns_empty_dict_without_purchases(tmp_path):
    repository = SQLitePurchaseRepository(tmp_path / "balances.db")

    assert repository.get_balances_by_store(uuid4()) == {}


def test_get_balances_by_store_preserves_precision_with_different_scales(
    tmp_path,
):
    repository = SQLitePurchaseRepository(tmp_path / "balances.db")
    store_id = uuid4()
    client_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal(100),
            accrued_amount=Decimal(100000000000000000000),
        ),
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal(100),
            accrued_amount=Decimal("0.00000000000000000001"),
        ),
    ]
    repository.add_new(purchases)
    repository.update_accruals(purchases)

    assert repository.get_balances_by_store(store_id) == {
        client_id: Decimal("100000000000000000000.00000000000000000001"),
    }


def test_get_balances_by_store_uses_active_unit_of_work_transaction(
    tmp_path,
):
    from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

    database_path = tmp_path / "balances.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(database_path, unit_of_work)

    store_id = uuid4()
    client_id = uuid4()

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal(100),
        accrued_amount=Decimal("42.75"),
    )

    with unit_of_work.transaction():
        repository.add_new([purchase])
        repository.update_accruals([purchase])

        assert repository.get_balances_by_store(store_id) == {
            client_id: Decimal("42.75"),
        }

    assert unit_of_work.connection is None
    assert repository.get_balances_by_store(store_id) == {
        client_id: Decimal("42.75"),
    }


def test_get_balances_by_store_rejects_non_finite_accrued_amount(
    tmp_path,
):
    import sqlite3

    import pytest

    database_path = tmp_path / "balances.db"
    repository = SQLitePurchaseRepository(database_path)

    store_id = uuid4()
    client_id = uuid4()

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal(100),
    )
    repository.add_new([purchase])

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute(
            "UPDATE purchases SET accrued_amount = ? WHERE id = ?",
            ("NaN", str(purchase.id)),
        )

    with pytest.raises(
        ValueError,
        match="Accrued amounts must be finite Decimals",
    ):
        repository.get_balances_by_store(store_id)
