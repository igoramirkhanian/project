from decimal import Decimal
from uuid import uuid4

import pytest

from application.initialize_bonus_ledger_use_case import (
    InitializeBonusLedgerUseCase,
)
from domain.bonus_operation_type import BonusOperationType
from domain.purchase import Purchase
from infrastructure.sqlite_bonus_ledger_repository import (
    SQLiteBonusLedgerRepository,
)
from infrastructure.sqlite_client_bonus_balance_repository import (
    SQLiteClientBonusBalanceRepository,
)
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_repositories(database_path):
    unit_of_work = SQLiteUnitOfWork(database_path)

    purchase_repository = SQLitePurchaseRepository(
        database_path,
        unit_of_work,
    )
    ledger_repository = SQLiteBonusLedgerRepository(
        database_path,
        unit_of_work,
    )
    projection_repository = SQLiteClientBonusBalanceRepository(
        database_path,
        unit_of_work,
    )

    return (
        unit_of_work,
        purchase_repository,
        ledger_repository,
        projection_repository,
    )


def test_initializes_ledger_and_projection_from_existing_balances(tmp_path):
    database_path = tmp_path / "bonus_ledger.db"
    (
        unit_of_work,
        purchase_repository,
        ledger_repository,
        projection_repository,
    ) = create_repositories(database_path)

    store_id = uuid4()
    client_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
            accrued_amount=Decimal("12.345678901234567890"),
        ),
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
            accrued_amount=Decimal("0.000000000000000001"),
        ),
    ]

    purchase_repository.add_new(purchases)
    purchase_repository.update_accruals(purchases)

    use_case = InitializeBonusLedgerUseCase(
        ledger_repository,
        purchase_repository,
        projection_repository,
    )

    with unit_of_work.transaction():
        result = use_case.execute(store_id)

    entries = ledger_repository.get_by_store(store_id)
    projections = projection_repository.get_by_store(store_id)

    expected_balance = Decimal("12.345678901234567891")

    assert result is True
    assert len(entries) == 1
    assert entries[0].client_id == client_id
    assert entries[0].bonus_delta == expected_balance
    assert entries[0].operation_type == BonusOperationType.OPENING_BALANCE
    assert ledger_repository.is_store_initialized(store_id)

    assert len(projections) == 1
    assert projections[0].client_id == client_id
    assert projections[0].balance == expected_balance


def test_repeated_initialization_does_not_create_duplicates(tmp_path):
    database_path = tmp_path / "bonus_ledger.db"
    (
        unit_of_work,
        purchase_repository,
        ledger_repository,
        projection_repository,
    ) = create_repositories(database_path)

    store_id = uuid4()
    client_id = uuid4()

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal("100.00"),
        accrued_amount=Decimal("25.50"),
    )

    purchase_repository.add_new([purchase])
    purchase_repository.update_accruals([purchase])

    use_case = InitializeBonusLedgerUseCase(
        ledger_repository,
        purchase_repository,
        projection_repository,
    )

    with unit_of_work.transaction():
        assert use_case.execute(store_id) is True

    with unit_of_work.transaction():
        assert use_case.execute(store_id) is False

    entries = ledger_repository.get_by_store(store_id)
    projections = projection_repository.get_by_store(store_id)

    assert len(entries) == 1
    assert entries[0].bonus_delta == Decimal("25.50")
    assert len(projections) == 1
    assert projections[0].balance == Decimal("25.50")


def test_initialization_rolls_back_ledger_projection_and_metadata(tmp_path):
    database_path = tmp_path / "bonus_ledger.db"
    (
        unit_of_work,
        purchase_repository,
        ledger_repository,
        projection_repository,
    ) = create_repositories(database_path)

    store_id = uuid4()
    client_id = uuid4()

    purchase = Purchase(
        id=uuid4(),
        client_id=client_id,
        store_id=store_id,
        value=Decimal("100.00"),
        accrued_amount=Decimal("30.00"),
    )

    purchase_repository.add_new([purchase])
    purchase_repository.update_accruals([purchase])

    use_case = InitializeBonusLedgerUseCase(
        ledger_repository,
        purchase_repository,
        projection_repository,
    )

    with pytest.raises(
        RuntimeError,
        match="Test rollback",
    ), unit_of_work.transaction():
        use_case.execute(store_id)
        raise RuntimeError("Test rollback")

    assert ledger_repository.get_by_store(store_id) == []
    assert projection_repository.get_by_store(store_id) == []
    assert not ledger_repository.is_store_initialized(store_id)
