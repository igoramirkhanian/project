from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from domain.bonus_ledger_entry import BonusLedgerEntry
from domain.bonus_operation_type import BonusOperationType


def create_entry(
    bonus_delta: Decimal = Decimal("10.00"),
    operation_type: BonusOperationType = BonusOperationType.RECALCULATION,
) -> BonusLedgerEntry:
    return BonusLedgerEntry.create(
        calculation_id=uuid4(),
        store_id=uuid4(),
        client_id=uuid4(),
        bonus_delta=bonus_delta,
        operation_type=operation_type,
    )


def test_create_entry_generates_uuid():
    entry = create_entry()

    assert isinstance(entry.id, UUID)


def test_entry_belongs_to_calculation():
    calculation_id = uuid4()

    entry = BonusLedgerEntry.create(
        calculation_id=calculation_id,
        store_id=uuid4(),
        client_id=uuid4(),
        bonus_delta=Decimal("10.00"),
        operation_type=BonusOperationType.RECALCULATION,
    )

    assert entry.calculation_id == calculation_id


def test_entry_belongs_to_store():
    store_id = uuid4()

    entry = BonusLedgerEntry.create(
        calculation_id=uuid4(),
        store_id=store_id,
        client_id=uuid4(),
        bonus_delta=Decimal("10.00"),
        operation_type=BonusOperationType.RECALCULATION,
    )

    assert entry.store_id == store_id


def test_entry_belongs_to_client():
    client_id = uuid4()

    entry = BonusLedgerEntry.create(
        calculation_id=uuid4(),
        store_id=uuid4(),
        client_id=client_id,
        bonus_delta=Decimal("10.00"),
        operation_type=BonusOperationType.RECALCULATION,
    )

    assert entry.client_id == client_id


@pytest.mark.parametrize(
    "bonus_delta",
    [
        Decimal("-10.00"),
        Decimal("0.00"),
        Decimal("10.00"),
    ],
)
def test_entry_accepts_positive_zero_and_negative_delta(
    bonus_delta: Decimal,
):
    entry = create_entry(bonus_delta=bonus_delta)

    assert entry.bonus_delta == bonus_delta


def test_entry_uses_decimal():
    entry = create_entry()

    assert isinstance(entry.bonus_delta, Decimal)


def test_entry_stores_operation_type():
    entry = create_entry(
        operation_type=BonusOperationType.OPENING_BALANCE,
    )

    assert entry.operation_type == BonusOperationType.OPENING_BALANCE


def test_entry_has_utc_creation_time():
    entry = create_entry()

    assert isinstance(entry.created_at, datetime)
    assert entry.created_at.tzinfo == UTC


def test_each_entry_gets_unique_id():
    entry_1 = create_entry()
    entry_2 = create_entry()

    assert entry_1.id != entry_2.id


def test_entry_is_immutable():
    entry = create_entry()

    with pytest.raises(AttributeError):
        attribute = "bonus_delta"
        setattr(entry, attribute, Decimal("20.00"))
