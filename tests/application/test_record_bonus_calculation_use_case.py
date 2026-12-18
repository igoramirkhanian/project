from decimal import Decimal, DecimalTuple
from typing import cast
from uuid import uuid4

import pytest

from application.record_bonus_calculation_use_case import (
    RecordBonusCalculationUseCase,
)
from domain.bonus_operation_type import BonusOperationType


class FakeBonusLedgerRepository:
    def __init__(self):
        self.entries = []

    def save_many(self, entries) -> None:
        self.entries.extend(entries)

    def get_by_store(self, store_id):
        return [entry for entry in self.entries if entry.store_id == store_id]

    def is_store_initialized(self, store_id):
        return False

    def mark_store_initialized(self, store_id):
        pass


class FakeClientBonusBalanceRepository:
    def __init__(self):
        self.balances = []

    def save_many(self, balances) -> None:
        self.balances.extend(balances)

    def get_by_store(self, store_id):
        return [balance for balance in self.balances if balance.store_id == store_id]


def create_use_case():
    ledger_repository = FakeBonusLedgerRepository()
    balance_repository = FakeClientBonusBalanceRepository()

    use_case = RecordBonusCalculationUseCase(
        ledger_repository=ledger_repository,
        client_bonus_balance_repository=balance_repository,
    )

    return use_case, ledger_repository, balance_repository


def test_records_positive_and_negative_balance_deltas():
    store_id = uuid4()
    calculation_id = uuid4()
    first_client = uuid4()
    second_client = uuid4()

    use_case, ledger, projection = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={
            first_client: Decimal("10.00"),
            second_client: Decimal("20.00"),
        },
        new_balances={
            first_client: Decimal("15.50"),
            second_client: Decimal("17.25"),
        },
    )

    entries = {entry.client_id: entry for entry in ledger.entries}
    balances = {balance.client_id: balance.balance for balance in projection.balances}

    assert entries[first_client].bonus_delta == Decimal("5.50")
    assert entries[second_client].bonus_delta == Decimal("-2.75")
    assert all(
        entry.operation_type == BonusOperationType.RECALCULATION
        for entry in ledger.entries
    )
    assert all(entry.calculation_id == calculation_id for entry in ledger.entries)
    assert balances == {
        first_client: Decimal("15.50"),
        second_client: Decimal("17.25"),
    }
    assert all(balance.store_id == store_id for balance in projection.balances)


def test_records_new_client_balance_as_positive_delta():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    use_case, ledger, projection = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={},
        new_balances={client_id: Decimal("12.75")},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("12.75")
    assert projection.balances[0].balance == Decimal("12.75")


def test_records_removed_client_balance_as_negative_delta():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    use_case, ledger, projection = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: Decimal("12.75")},
        new_balances={},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("-12.75")
    assert projection.balances[0].balance == Decimal(0)


def test_does_not_record_zero_deltas():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    use_case, ledger, projection = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: Decimal("10.00")},
        new_balances={client_id: Decimal("10.00")},
    )

    assert ledger.entries == []
    assert len(projection.balances) == 1
    assert projection.balances[0].balance == Decimal("10.00")


def test_preserves_high_decimal_precision():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    old_balance = Decimal("12345678901234567890.12345678901234567890")
    new_balance = Decimal("12345678901234567890.12345678901234567891")

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: old_balance},
        new_balances={client_id: new_balance},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("0.00000000000000000001")


@pytest.mark.parametrize(
    "invalid_balance",
    [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")],
)
def test_rejects_non_finite_balances(invalid_balance):
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    use_case, ledger, projection = create_use_case()

    with pytest.raises(ValueError, match="^Balances must be finite$"):
        use_case.execute(
            store_id=store_id,
            calculation_id=calculation_id,
            old_balances={client_id: Decimal(0)},
            new_balances={client_id: invalid_balance},
        )

    assert ledger.entries == []
    assert projection.balances == []


def test_preserves_precision_when_subtracting_large_and_small_balances():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    old_balance = Decimal("12345678901234567890123456789.0")
    new_balance = Decimal("0.01")

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: old_balance},
        new_balances={client_id: new_balance},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("-12345678901234567890123456788.99")


def test_preserves_precision_for_many_fractional_digits():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    old_balance = Decimal("0.00000000000000000000000000001")
    new_balance = Decimal(0)

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: old_balance},
        new_balances={client_id: new_balance},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("-0.00000000000000000000000000001")


def test_preserves_precision_when_subtracting_close_high_precision_balances():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    old_balance = Decimal("123456789012345678901234567890.12345678901234567890")
    new_balance = Decimal("123456789012345678901234567890.12345678901234567891")

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: old_balance},
        new_balances={client_id: new_balance},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal("0.00000000000000000001")


def test_preserves_precision_for_large_balance_with_fractional_exponent():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    old_balance = Decimal("123456789012345678901234567890.12345678901234567890")
    new_balance = Decimal("0.01")

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: old_balance},
        new_balances={client_id: new_balance},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].bonus_delta == Decimal(
        "-123456789012345678901234567890.11345678901234567890"
    )


def test_records_store_id_in_bonus_ledger_entry():
    store_id = uuid4()
    calculation_id = uuid4()
    client_id = uuid4()

    use_case, ledger, _ = create_use_case()

    use_case.execute(
        store_id=store_id,
        calculation_id=calculation_id,
        old_balances={client_id: Decimal("10.00")},
        new_balances={client_id: Decimal("15.00")},
    )

    assert len(ledger.entries) == 1
    assert ledger.entries[0].store_id == store_id


def test_required_precision_has_minimum_of_28():
    assert (
        RecordBonusCalculationUseCase._required_precision(
            Decimal("10.00"),
            Decimal("20.00"),
        )
        == 28
    )


def test_required_precision_accounts_for_decimal_exponent():
    balance = Decimal("12345678901234567890.12345678901234567890")

    assert (
        RecordBonusCalculationUseCase._required_precision(
            balance,
            balance,
        )
        == 62
    )


def test_required_precision_rejects_non_integer_exponent():
    class CustomDecimal(Decimal):
        def as_tuple(self) -> DecimalTuple:
            return cast(
                DecimalTuple,
                type(
                    "DecimalTuple",
                    (),
                    {
                        "exponent": "custom",
                        "digits": (1,),
                    },
                )(),
            )

    with pytest.raises(
        TypeError,
        match="^Balance exponent must be an integer$",
    ):
        RecordBonusCalculationUseCase._required_precision(
            CustomDecimal("10.00"),
            Decimal("20.00"),
        )
