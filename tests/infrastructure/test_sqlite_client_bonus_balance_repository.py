from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from domain.client_bonus_balance import ClientBonusBalance
from infrastructure.sqlite_client_bonus_balance_repository import (
    SQLiteClientBonusBalanceRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def test_save_many_and_get_by_store_preserve_decimal_precision(tmp_path):
    repository = SQLiteClientBonusBalanceRepository(tmp_path / "balances.db")
    store_id = uuid4()
    client_id = uuid4()
    amount = Decimal("12345678901234567890.12345678901234567890")

    balance = ClientBonusBalance(
        store_id=store_id,
        client_id=client_id,
        balance=amount,
    )

    repository.save_many([balance])

    assert repository.get_by_store(store_id) == [balance]


def test_save_many_updates_existing_balance_without_duplicates(tmp_path):
    repository = SQLiteClientBonusBalanceRepository(tmp_path / "balances.db")
    store_id = uuid4()
    client_id = uuid4()

    first_balance = ClientBonusBalance(
        store_id=store_id,
        client_id=client_id,
        balance=Decimal("10.00"),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    second_balance = ClientBonusBalance(
        store_id=store_id,
        client_id=client_id,
        balance=Decimal("25.50"),
        updated_at=datetime(2026, 1, 2, tzinfo=UTC),
    )

    repository.save_many([first_balance])
    repository.save_many([second_balance])

    assert repository.get_by_store(store_id) == [second_balance]


def test_get_by_store_does_not_return_other_stores(tmp_path):
    repository = SQLiteClientBonusBalanceRepository(tmp_path / "balances.db")
    first_store = uuid4()
    second_store = uuid4()
    client_id = uuid4()

    first_balance = ClientBonusBalance(
        store_id=first_store,
        client_id=client_id,
        balance=Decimal("10.00"),
    )
    second_balance = ClientBonusBalance(
        store_id=second_store,
        client_id=client_id,
        balance=Decimal("90.00"),
    )

    repository.save_many([first_balance, second_balance])

    assert repository.get_by_store(first_store) == [first_balance]


def test_get_by_store_returns_empty_list_without_balances(tmp_path):
    repository = SQLiteClientBonusBalanceRepository(tmp_path / "balances.db")

    assert repository.get_by_store(uuid4()) == []


def test_save_many_uses_active_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "balances.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteClientBonusBalanceRepository(
        database_path,
        unit_of_work,
    )

    store_id = uuid4()
    client_id = uuid4()
    balance = ClientBonusBalance(
        store_id=store_id,
        client_id=client_id,
        balance=Decimal("42.75"),
    )

    with unit_of_work.transaction():
        repository.save_many([balance])
        assert repository.get_by_store(store_id) == [balance]

    assert unit_of_work.connection is None
    assert repository.get_by_store(store_id) == [balance]


def test_save_many_rolls_back_with_unit_of_work(tmp_path):
    database_path = tmp_path / "balances.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteClientBonusBalanceRepository(
        database_path,
        unit_of_work,
    )

    store_id = uuid4()
    balance = ClientBonusBalance(
        store_id=store_id,
        client_id=uuid4(),
        balance=Decimal("42.75"),
    )

    try:
        with unit_of_work.transaction():
            repository.save_many([balance])
            raise RuntimeError("Test rollback")
    except RuntimeError as error:
        assert str(error) == "Test rollback"

    assert repository.get_by_store(store_id) == []
