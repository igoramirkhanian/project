import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.bonus_ledger_entry import BonusLedgerEntry
from domain.bonus_operation_type import BonusOperationType
from infrastructure.sqlite_bonus_ledger_repository import (
    SQLiteBonusLedgerRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def make_entry(
    store_id=None,
    client_id=None,
    calculation_id=None,
    bonus_delta=Decimal("12.345678901234567890"),
):
    return BonusLedgerEntry(
        id=uuid4(),
        calculation_id=calculation_id or uuid4(),
        store_id=store_id or uuid4(),
        client_id=client_id or uuid4(),
        bonus_delta=bonus_delta,
        operation_type=BonusOperationType.RECALCULATION,
        created_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
    )


def test_save_and_get_by_store_preserves_entry(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    entry = make_entry()

    repository.save_many([entry])

    assert repository.get_by_store(entry.store_id) == [entry]


def test_save_preserves_decimal_precision(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    entry = make_entry(bonus_delta=Decimal("12345678901234567890.12345678901234567890"))

    repository.save_many([entry])

    result = repository.get_by_store(entry.store_id)

    assert result[0].bonus_delta == entry.bonus_delta
    assert isinstance(result[0].bonus_delta, Decimal)


def test_get_by_store_does_not_return_other_stores_entries(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    first_entry = make_entry()
    second_entry = make_entry()

    repository.save_many([first_entry, second_entry])

    assert repository.get_by_store(first_entry.store_id) == [first_entry]


def test_duplicate_calculation_store_client_is_rejected(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    entry = make_entry()
    duplicate = make_entry(
        store_id=entry.store_id,
        client_id=entry.client_id,
        calculation_id=entry.calculation_id,
    )

    repository.save_many([entry])

    with pytest.raises(sqlite3.IntegrityError):
        repository.save_many([duplicate])

    assert repository.get_by_store(entry.store_id) == [entry]


def test_save_many_rolls_back_with_unit_of_work(tmp_path):
    database_path = tmp_path / "test.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteBonusLedgerRepository(database_path, unit_of_work)
    entry = make_entry()

    with pytest.raises(RuntimeError), unit_of_work.transaction():
        repository.save_many([entry])
        raise RuntimeError("Test rollback")

    assert repository.get_by_store(entry.store_id) == []


def test_store_is_not_initialized_by_default(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)

    assert not repository.is_store_initialized(uuid4())


def test_mark_store_initialized(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    store_id = uuid4()

    repository.mark_store_initialized(store_id)

    assert repository.is_store_initialized(store_id)


def test_initialization_is_independent_between_stores(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    first_store_id = uuid4()
    second_store_id = uuid4()

    repository.mark_store_initialized(first_store_id)

    assert repository.is_store_initialized(first_store_id)
    assert not repository.is_store_initialized(second_store_id)


def test_duplicate_store_initialization_is_rejected(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLiteBonusLedgerRepository(database_path)
    store_id = uuid4()

    repository.mark_store_initialized(store_id)

    with pytest.raises(sqlite3.IntegrityError):
        repository.mark_store_initialized(store_id)

    assert repository.is_store_initialized(store_id)


def test_store_initialization_rolls_back_with_unit_of_work(tmp_path):
    database_path = tmp_path / "test.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteBonusLedgerRepository(database_path, unit_of_work)
    store_id = uuid4()

    with pytest.raises(RuntimeError), unit_of_work.transaction():
        repository.mark_store_initialized(store_id)
        assert repository.is_store_initialized(store_id)
        raise RuntimeError("Test rollback")

    assert not repository.is_store_initialized(store_id)
