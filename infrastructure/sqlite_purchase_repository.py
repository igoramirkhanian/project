import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from decimal import Decimal, localcontext
from pathlib import Path
from typing import cast
from uuid import UUID

from application.unit_of_work import UnitOfWork
from domain.purchase import Purchase
from domain.purchase_status import PurchaseStatus


class SQLitePurchaseRepository:

    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    store_id TEXT NOT NULL,
                    value TEXT NOT NULL
                )
                """)

            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(purchases)").fetchall()
            }

            if "accrued_amount" not in columns:
                connection.execute("""
                    ALTER TABLE purchases
                    ADD COLUMN accrued_amount TEXT NOT NULL DEFAULT '0.00'
                    """)

            if "status" not in columns:
                connection.execute("""
                    ALTER TABLE purchases
                    ADD COLUMN status TEXT NOT NULL DEFAULT 'active'
                    """)

            connection.commit()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self.unit_of_work is not None:
            active_connection = self.unit_of_work.connection

            if active_connection is not None:
                yield cast(sqlite3.Connection, active_connection)
                return

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            yield connection

    def add_new(self, purchases: list[Purchase]) -> int:
        with self._connection() as connection:
            previous_changes = connection.total_changes

            connection.executemany(
                """
                INSERT OR IGNORE INTO purchases (
                    id,
                    client_id,
                    store_id,
                    value
                )
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        str(purchase.id),
                        str(purchase.client_id),
                        str(purchase.store_id),
                        str(purchase.value),
                    )
                    for purchase in purchases
                ],
            )

            return connection.total_changes - previous_changes

    def get_by_ids(self, ids: list[UUID]) -> list[Purchase]:
        if not ids:
            return []

        purchases_by_id = {}

        with self._connection() as connection:
            for start in range(0, len(ids), 900):
                batch = ids[start : start + 900]
                placeholders = ", ".join("?" for _ in batch)

                query_parts = (
                    "SELECT id, client_id, store_id, value, accrued_amount, status ",
                    "FROM purchases WHERE id IN (",
                    placeholders,
                    ")",
                )
                query = "".join(query_parts)

                rows = connection.execute(
                    query,
                    [str(purchase_id) for purchase_id in batch],
                ).fetchall()

                for row in rows:
                    purchase = Purchase(
                        id=UUID(row[0]),
                        client_id=UUID(row[1]),
                        store_id=UUID(row[2]),
                        value=Decimal(row[3]),
                        accrued_amount=Decimal(row[4]),
                        status=PurchaseStatus(row[5]),
                    )
                    purchases_by_id[purchase.id] = purchase

        return [
            purchases_by_id[purchase_id]
            for purchase_id in ids
            if purchase_id in purchases_by_id
        ]

    def get_by_store(self, store_id: UUID) -> list[Purchase]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    client_id,
                    store_id,
                    value,
                    accrued_amount,
                    status
                FROM purchases
                WHERE store_id = ?
                ORDER BY rowid
                """,
                (str(store_id),),
            ).fetchall()

        return [
            Purchase(
                id=UUID(row[0]),
                client_id=UUID(row[1]),
                store_id=UUID(row[2]),
                value=Decimal(row[3]),
                accrued_amount=Decimal(row[4]),
                status=PurchaseStatus(row[5]),
            )
            for row in rows
        ]

    def update_accruals(self, purchases: list[Purchase]) -> None:
        with self._connection() as connection:
            connection.executemany(
                """
                UPDATE purchases
                SET accrued_amount = ?, status = ?
                WHERE id = ?
                """,
                [
                    (
                        str(purchase.accrued_amount),
                        purchase.status.value,
                        str(purchase.id),
                    )
                    for purchase in purchases
                ],
            )

    def get_active_by_store(self, store_id: UUID) -> list[Purchase]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    client_id,
                    store_id,
                    value,
                    accrued_amount,
                    status
                FROM purchases
                WHERE store_id = ? AND status = ?
                ORDER BY rowid
                """,
                (str(store_id), PurchaseStatus.ACTIVE.value),
            ).fetchall()

        return [
            Purchase(
                id=UUID(row[0]),
                client_id=UUID(row[1]),
                store_id=UUID(row[2]),
                value=Decimal(row[3]),
                accrued_amount=Decimal(row[4]),
                status=PurchaseStatus(row[5]),
            )
            for row in rows
        ]

    def get_balances_by_store(self, store_id: UUID) -> dict[UUID, Decimal]:
        balances: dict[UUID, Decimal] = {}

        with self._connection() as connection:
            cursor = connection.execute(
                """
                SELECT client_id, accrued_amount
                FROM purchases
                WHERE store_id = ?
                ORDER BY rowid
                """,
                (str(store_id),),
            )

            for client_id, accrued_amount in cursor:
                client_uuid = UUID(client_id)
                amount = Decimal(accrued_amount)
                current_balance = balances.get(client_uuid, Decimal(0))

                amount_exponent = amount.as_tuple().exponent
                balance_exponent = current_balance.as_tuple().exponent

                if (
                    not amount.is_finite()
                    or not current_balance.is_finite()
                    or not isinstance(amount_exponent, int)
                    or not isinstance(balance_exponent, int)
                ):
                    raise ValueError("Accrued amounts must be finite Decimals")

                highest_position = max(
                    amount.adjusted(),
                    current_balance.adjusted(),
                )
                lowest_position = min(
                    amount_exponent,
                    balance_exponent,
                )
                required_precision = highest_position - lowest_position + 2

                with localcontext() as context:
                    context.prec = max(context.prec, required_precision)
                    balances[client_uuid] = current_balance + amount

        return balances
