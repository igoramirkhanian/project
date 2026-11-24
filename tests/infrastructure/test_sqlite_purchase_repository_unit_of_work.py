import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.purchase import Purchase
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def test_repository_uses_shared_transaction_and_commits(tmp_path):
    database_path = tmp_path / "test.db"
    uow = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(database_path, uow)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    with uow.transaction():
        repository.add_new([purchase])

    assert repository.get_by_ids([purchase.id]) == [purchase]


def test_repository_changes_are_rolled_back_with_transaction(tmp_path):
    database_path = tmp_path / "test.db"
    uow = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(database_path, uow)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    with pytest.raises(ValueError), uow.transaction():
        repository.add_new([purchase])
        raise ValueError("Test error")

    assert repository.get_by_ids([purchase.id]) == []


def test_repository_update_is_rolled_back_with_transaction(tmp_path):
    database_path = tmp_path / "test.db"
    uow = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(database_path, uow)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )
    repository.add_new([purchase])

    updated_purchase = replace(
        purchase,
        accrued_amount=Decimal("20.00"),
    )

    with pytest.raises(ValueError), uow.transaction():
        repository.update_accruals([updated_purchase])
        raise ValueError("Test error")

    result = repository.get_by_ids([purchase.id])

    assert result[0].accrued_amount == Decimal("0.00")


def test_repository_uses_same_connection_for_all_operations(tmp_path):
    database_path = tmp_path / "test.db"
    uow = SQLiteUnitOfWork(database_path)
    repository = SQLitePurchaseRepository(database_path, uow)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    with uow.transaction() as connection:
        repository.add_new([purchase])

        assert uow.connection is connection
        assert repository.get_by_ids([purchase.id]) == [purchase]

    with closing(sqlite3.connect(database_path)) as connection, connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 1
