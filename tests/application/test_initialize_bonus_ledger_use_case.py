from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from application.initialize_bonus_ledger_use_case import (
    InitializeBonusLedgerUseCase,
)
from domain.bonus_operation_type import BonusOperationType


class FakeBonusLedgerRepository:
    def __init__(self):
        self.initialized_stores: set[UUID] = set()
        self.entries = []
        self.should_raise = False

    def get_by_store(self, store_id: UUID):
        return [entry for entry in self.entries if entry.store_id == store_id]

    def is_store_initialized(self, store_id: UUID) -> bool:
        return store_id in self.initialized_stores

    def save_many(self, entries) -> None:
        if self.should_raise:
            raise RuntimeError("Ledger save failed")

        self.entries.extend(entries)

    def mark_store_initialized(self, store_id: UUID) -> None:
        self.initialized_stores.add(store_id)


class FakePurchaseBalancesRepository:
    def __init__(self, balances):
        self.balances = balances
        self.received_store_id = None

    def get_balances_by_store(self, store_id: UUID):
        self.received_store_id = store_id
        return self.balances


class FakeClientBonusBalanceRepository:
    def __init__(self):
        self.balances = []
        self.should_raise = False

    def save_many(self, balances) -> None:
        if self.should_raise:
            raise RuntimeError("Projection save failed")

        self.balances.extend(balances)

    def get_by_store(self, store_id: UUID):
        return [balance for balance in self.balances if balance.store_id == store_id]


def create_use_case(balances):
    ledger_repository = FakeBonusLedgerRepository()
    purchase_repository = FakePurchaseBalancesRepository(balances)
    projection_repository = FakeClientBonusBalanceRepository()

    use_case = InitializeBonusLedgerUseCase(
        ledger_repository,
        purchase_repository,
        projection_repository,
    )

    return (
        use_case,
        ledger_repository,
        purchase_repository,
        projection_repository,
    )


def test_initializes_ledger_and_current_balances():
    store_id = uuid4()
    first_client_id = uuid4()
    second_client_id = uuid4()

    (
        use_case,
        ledger_repository,
        balances_repository,
        projection_repository,
    ) = create_use_case(
        {
            first_client_id: Decimal("12.345"),
            second_client_id: Decimal("98.765"),
        }
    )

    result = use_case.execute(store_id)

    assert result is True
    assert balances_repository.received_store_id == store_id
    assert ledger_repository.is_store_initialized(store_id)
    assert len(ledger_repository.entries) == 2
    assert len(projection_repository.balances) == 2

    entries_by_client = {entry.client_id: entry for entry in ledger_repository.entries}
    projections_by_client = {
        balance.client_id: balance for balance in projection_repository.balances
    }

    assert entries_by_client[first_client_id].bonus_delta == Decimal("12.345")
    assert entries_by_client[second_client_id].bonus_delta == Decimal("98.765")

    assert projections_by_client[first_client_id].balance == Decimal("12.345")
    assert projections_by_client[second_client_id].balance == Decimal("98.765")

    assert all(
        entry.operation_type == BonusOperationType.OPENING_BALANCE
        for entry in ledger_repository.entries
    )

    assert len({entry.calculation_id for entry in ledger_repository.entries}) == 1


def test_does_not_initialize_store_twice():
    store_id = uuid4()
    (
        use_case,
        ledger_repository,
        balances_repository,
        projection_repository,
    ) = create_use_case({uuid4(): Decimal("10.00")})

    ledger_repository.initialized_stores.add(store_id)

    result = use_case.execute(store_id)

    assert result is False
    assert ledger_repository.entries == []
    assert balances_repository.received_store_id is None
    assert projection_repository.balances == []


def test_initializes_empty_store():
    store_id = uuid4()
    (
        use_case,
        ledger_repository,
        _,
        projection_repository,
    ) = create_use_case({})

    result = use_case.execute(store_id)

    assert result is True
    assert ledger_repository.entries == []
    assert projection_repository.balances == []
    assert ledger_repository.is_store_initialized(store_id)


def test_does_not_mark_store_initialized_when_ledger_save_fails():
    store_id = uuid4()
    (
        use_case,
        ledger_repository,
        _,
        projection_repository,
    ) = create_use_case({uuid4(): Decimal("10.00")})

    ledger_repository.should_raise = True

    with pytest.raises(RuntimeError, match="Ledger save failed"):
        use_case.execute(store_id)

    assert not ledger_repository.is_store_initialized(store_id)
    assert ledger_repository.entries == []
    assert projection_repository.balances == []


def test_does_not_mark_store_initialized_when_projection_save_fails():
    store_id = uuid4()
    (
        use_case,
        ledger_repository,
        _,
        projection_repository,
    ) = create_use_case({uuid4(): Decimal("10.00")})

    projection_repository.should_raise = True

    with pytest.raises(RuntimeError, match="Projection save failed"):
        use_case.execute(store_id)

    assert not ledger_repository.is_store_initialized(store_id)
    assert projection_repository.balances == []
