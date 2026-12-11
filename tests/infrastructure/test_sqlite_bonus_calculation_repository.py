import sqlite3
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from domain.bonus_calculation import BonusCalculation
from infrastructure.sqlite_bonus_calculation_repository import (
    SQLiteBonusCalculationRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

REQUEST_HASH = "a" * 64


def make_calculation(
    store_id: UUID | None = None,
    idempotency_key: str | None = "request-1",
) -> BonusCalculation:
    return BonusCalculation(
        id=uuid4(),
        store_id=store_id or uuid4(),
        idempotency_key=idempotency_key,
        request_hash=REQUEST_HASH,
        created_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
    )


def require_idempotency_key(calculation: BonusCalculation) -> str:
    if calculation.idempotency_key is None:
        raise AssertionError("Expected an idempotency key")
    return calculation.idempotency_key


def test_save_and_get_by_idempotency_key(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")
    calculation = make_calculation()

    repository.save(calculation)

    assert (
        repository.get_by_idempotency_key(
            calculation.store_id,
            require_idempotency_key(calculation),
        )
        == calculation
    )


def test_get_by_idempotency_key_returns_none_for_unknown_key(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")

    assert repository.get_by_idempotency_key(uuid4(), "unknown") is None


def test_idempotency_key_must_be_unique_within_store(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")
    calculation = make_calculation()
    duplicate = make_calculation(
        store_id=calculation.store_id,
        idempotency_key=require_idempotency_key(calculation),
    )

    repository.save(calculation)

    with pytest.raises(sqlite3.IntegrityError):
        repository.save(duplicate)


def test_same_idempotency_key_is_allowed_for_different_stores(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")
    first = make_calculation()
    second = make_calculation(idempotency_key=first.idempotency_key)

    repository.save(first)
    repository.save(second)

    assert (
        repository.get_by_idempotency_key(
            first.store_id,
            require_idempotency_key(first),
        )
        == first
    )

    assert (
        repository.get_by_idempotency_key(
            second.store_id,
            require_idempotency_key(second),
        )
        == second
    )


def test_multiple_calculations_without_idempotency_key_are_allowed(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")
    first = make_calculation(idempotency_key=None)
    second = make_calculation(
        store_id=first.store_id,
        idempotency_key=None,
    )

    repository.save(first)
    repository.save(second)

    assert (
        repository.get_by_idempotency_key(
            first.store_id,
            "unknown",
        )
        is None
    )


def test_created_at_preserves_utc_timezone(tmp_path):
    repository = SQLiteBonusCalculationRepository(tmp_path / "calculations.db")
    calculation = make_calculation()

    repository.save(calculation)

    restored = repository.get_by_idempotency_key(
        calculation.store_id,
        require_idempotency_key(calculation),
    )

    assert restored is not None
    assert restored.created_at == calculation.created_at
    assert restored.created_at.tzinfo == UTC


def test_save_uses_active_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "calculations.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteBonusCalculationRepository(
        database_path,
        unit_of_work,
    )
    calculation = make_calculation()

    with unit_of_work.transaction():
        repository.save(calculation)
        assert (
            repository.get_by_idempotency_key(
                calculation.store_id,
                require_idempotency_key(calculation),
            )
            == calculation
        )

    assert (
        repository.get_by_idempotency_key(
            calculation.store_id,
            require_idempotency_key(calculation),
        )
        == calculation
    )


def test_save_rolls_back_with_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "calculations.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteBonusCalculationRepository(
        database_path,
        unit_of_work,
    )
    calculation = make_calculation()

    with pytest.raises(ValueError), unit_of_work.transaction():
        repository.save(calculation)
        raise ValueError("Test rollback")

    assert (
        repository.get_by_idempotency_key(
            calculation.store_id,
            require_idempotency_key(calculation),
        )
        is None
    )
