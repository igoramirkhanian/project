from contextlib import closing, contextmanager
from decimal import Decimal
from uuid import uuid4

from domain.purchase import Purchase
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)


def test_add_new_adds_purchase_when_id_does_not_exist(tmp_path):
    database_path = tmp_path / "test.db"

    repository = SQLitePurchaseRepository(database_path)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    repository.add_new([purchase])

    with repository_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, client_id, store_id, value
            FROM purchases
            WHERE id = ?
            """,
            (str(purchase.id),),
        ).fetchone()

    assert row == (
        str(purchase.id),
        str(purchase.client_id),
        str(purchase.store_id),
        "100.00",
    )


def test_add_new_does_not_add_purchase_when_id_already_exists(
    tmp_path,
):
    database_path = tmp_path / "test.db"

    repository = SQLitePurchaseRepository(database_path)

    purchase_id = uuid4()
    client_id = uuid4()
    store_id = uuid4()

    old_purchase = Purchase(
        id=purchase_id,
        client_id=client_id,
        store_id=store_id,
        value=Decimal("100.00"),
    )

    new_purchase_with_same_id = Purchase(
        id=purchase_id,
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("999.00"),
    )

    repository.add_new([old_purchase])
    repository.add_new([new_purchase_with_same_id])

    with repository_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, client_id, store_id, value
            FROM purchases
            WHERE id = ?
            """,
            (str(purchase_id),),
        ).fetchone()

    assert row == (
        str(old_purchase.id),
        str(old_purchase.client_id),
        str(old_purchase.store_id),
        "100.00",
    )


@contextmanager
def repository_connection(database_path):
    import sqlite3

    with closing(sqlite3.connect(database_path)) as connection, connection:
        yield connection


def test_add_new_handles_mixed_existing_and_new_purchases(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    client_id = uuid4()
    store_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(4)
    ]

    repository.add_new(purchases[:2])
    repository.add_new(purchases)

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 4


def test_add_new_is_idempotent(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    client_id = uuid4()
    store_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(4)
    ]

    repository.add_new(purchases)
    repository.add_new(purchases)
    repository.add_new(purchases)

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 4


def test_concurrent_add_new_does_not_create_duplicates(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    client_id = uuid4()
    store_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(100)
    ]

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(repository.add_new, purchases) for _ in range(2)]

        for future in futures:
            future.result()

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 100


def test_add_new_preserves_purchases_between_repository_instances(
    tmp_path,
):
    database_path = tmp_path / "test.db"

    first_repository = SQLitePurchaseRepository(database_path)

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=uuid4(),
            value=Decimal("100.00"),
        )
        for _ in range(4)
    ]

    first_repository.add_new(purchases)

    second_repository = SQLitePurchaseRepository(database_path)
    second_repository.add_new(purchases)

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 4


def test_add_new_ignores_duplicate_id_and_saves_other_purchases(
    tmp_path,
):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    duplicate_id = uuid4()

    first_purchase = Purchase(
        id=duplicate_id,
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    duplicate_purchase = Purchase(
        id=duplicate_id,
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("200.00"),
    )

    new_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("300.00"),
    )

    repository.add_new([first_purchase])
    repository.add_new([duplicate_purchase, new_purchase])

    with repository_connection(database_path) as connection:
        rows = connection.execute(
            "SELECT id, value FROM purchases ORDER BY value"
        ).fetchall()

    assert len(rows) == 2
    assert rows[0] == (str(duplicate_id), "100.00")
    assert rows[1] == (str(new_purchase.id), "300.00")


def test_add_new_handles_empty_list(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    repository.add_new([])

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 0


def test_add_new_saves_1000000_purchases(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    client_id = uuid4()
    store_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(10_000)
    ]

    repository.add_new(purchases)

    with repository_connection(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 10_000


def test_get_by_ids_returns_existing_purchases(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=uuid4(),
            value=Decimal("100.00"),
        )
        for _ in range(3)
    ]

    repository.add_new(purchases)

    result = repository.get_by_ids([purchases[0].id, purchases[2].id])

    assert result == [purchases[0], purchases[2]]


def test_get_by_ids_ignores_unknown_ids(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    repository.add_new([purchase])

    result = repository.get_by_ids([purchase.id, uuid4()])

    assert result == [purchase]


def test_get_by_ids_preserves_purchase_types(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("123.45"),
    )

    repository.add_new([purchase])

    result = repository.get_by_ids([purchase.id])

    assert result[0].id == purchase.id
    assert isinstance(result[0].id, type(purchase.id))
    assert isinstance(result[0].client_id, type(purchase.client_id))
    assert isinstance(result[0].store_id, type(purchase.store_id))
    assert result[0].value == Decimal("123.45")
    assert isinstance(result[0].value, Decimal)


def test_get_by_ids_returns_empty_list_for_empty_ids(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    result = repository.get_by_ids([])

    assert result == []


def test_get_by_store_returns_all_store_purchases(tmp_path):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    store_id = uuid4()
    client_id = uuid4()

    purchases = [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(3)
    ]

    repository.add_new(purchases)

    result = repository.get_by_store(store_id)

    assert result == purchases


def test_get_by_store_does_not_return_other_store_purchases(
    tmp_path,
):
    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    first_store_id = uuid4()
    second_store_id = uuid4()

    first_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=first_store_id,
        value=Decimal("100.00"),
    )

    second_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=second_store_id,
        value=Decimal("200.00"),
    )

    repository.add_new([first_purchase, second_purchase])

    result = repository.get_by_store(first_store_id)

    assert result == [first_purchase]


def test_repository_migrates_old_table_with_default_values(tmp_path):

    from domain.purchase_status import PurchaseStatus

    database_path = tmp_path / "old.db"

    purchase_id = uuid4()
    client_id = uuid4()
    store_id = uuid4()

    with repository_connection(database_path) as connection:
        connection.execute("""
            CREATE TABLE purchases (
                id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                store_id TEXT NOT NULL,
                value TEXT NOT NULL
            )
            """)

        connection.execute(
            """
            INSERT INTO purchases (id, client_id, store_id, value)
            VALUES (?, ?, ?, ?)
            """,
            (
                str(purchase_id),
                str(client_id),
                str(store_id),
                "100.00",
            ),
        )

    SQLitePurchaseRepository(database_path)

    with repository_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT accrued_amount, status
            FROM purchases
            WHERE id = ?
            """,
            (str(purchase_id),),
        ).fetchone()

    assert row == ("0.00", PurchaseStatus.ACTIVE.value)


def test_get_by_ids_restores_accrued_amount_and_status(tmp_path):

    from domain.purchase_status import PurchaseStatus

    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    repository.add_new([purchase])

    with repository_connection(database_path) as connection:
        connection.execute(
            """
            UPDATE purchases
            SET accrued_amount = ?, status = ?
            WHERE id = ?
            """,
            ("25.00", "completed", str(purchase.id)),
        )

    result = repository.get_by_ids([purchase.id])

    assert result[0].accrued_amount == Decimal("25.00")
    assert result[0].status == PurchaseStatus.COMPLETED


def test_get_by_store_restores_accrued_amount_and_status(tmp_path):

    from domain.purchase_status import PurchaseStatus

    database_path = tmp_path / "test.db"
    repository = SQLitePurchaseRepository(database_path)

    purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    repository.add_new([purchase])

    with repository_connection(database_path) as connection:
        connection.execute(
            """
            UPDATE purchases
            SET accrued_amount = ?, status = ?
            WHERE id = ?
            """,
            ("12.50", "active", str(purchase.id)),
        )

    result = repository.get_by_store(purchase.store_id)

    assert result[0].accrued_amount == Decimal("12.50")
    assert result[0].status == PurchaseStatus.ACTIVE


def test_update_accruals_saves_amount_and_status_without_changing_value(
    tmp_path,
):
    from dataclasses import replace
    from uuid import uuid4

    from domain.purchase import Purchase
    from domain.purchase_status import PurchaseStatus
    from infrastructure.sqlite_purchase_repository import (
        SQLitePurchaseRepository,
    )

    repository = SQLitePurchaseRepository(tmp_path / "test.db")

    active_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("100.00"),
    )

    completed_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=uuid4(),
        value=Decimal("200.00"),
    )

    repository.add_new([active_purchase, completed_purchase])
    repository.update_accruals([active_purchase, completed_purchase])

    updated_active = replace(
        active_purchase,
        accrued_amount=Decimal("12.50"),
    )

    updated_completed = replace(
        completed_purchase,
        accrued_amount=Decimal("50.00"),
        status=PurchaseStatus.COMPLETED,
    )

    repository.update_accruals([updated_active, updated_completed])

    stored = repository.get_by_ids([active_purchase.id, completed_purchase.id])

    assert stored[0].accrued_amount == Decimal("12.50")
    assert stored[0].status == PurchaseStatus.ACTIVE
    assert stored[0].value == Decimal("100.00")

    assert stored[1].accrued_amount == Decimal("50.00")
    assert stored[1].status == PurchaseStatus.COMPLETED
    assert stored[1].value == Decimal("200.00")


def test_get_active_by_store_returns_only_active_purchases(tmp_path):
    from uuid import uuid4

    from domain.purchase import Purchase
    from domain.purchase_status import PurchaseStatus
    from infrastructure.sqlite_purchase_repository import (
        SQLitePurchaseRepository,
    )

    repository = SQLitePurchaseRepository(tmp_path / "test.db")

    store_id = uuid4()

    active_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=store_id,
        value=Decimal("100.00"),
        accrued_amount=Decimal("12.50"),
    )

    completed_purchase = Purchase(
        id=uuid4(),
        client_id=uuid4(),
        store_id=store_id,
        value=Decimal("200.00"),
        accrued_amount=Decimal("50.00"),
        status=PurchaseStatus.COMPLETED,
    )

    repository.add_new([active_purchase, completed_purchase])
    repository.update_accruals([active_purchase, completed_purchase])

    result = repository.get_active_by_store(store_id)

    assert len(result) == 1
    assert result[0].id == active_purchase.id
    assert result[0].value == Decimal("100.00")
    assert result[0].accrued_amount == Decimal("12.50")
    assert result[0].status == PurchaseStatus.ACTIVE
