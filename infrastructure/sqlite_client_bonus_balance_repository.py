import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import cast
from uuid import UUID

from application.client_bonus_balance_repository import (
    ClientBonusBalanceRepository,
)
from application.unit_of_work import UnitOfWork
from domain.client_bonus_balance import ClientBonusBalance


class SQLiteClientBonusBalanceRepository(ClientBonusBalanceRepository):
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS client_bonus_balances (
                    store_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    balance TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (store_id, client_id)
                )
                """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_client_bonus_balances_store
                ON client_bonus_balances (store_id)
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

    def save_many(self, balances: list[ClientBonusBalance]) -> None:
        if not balances:
            return

        with self._connection() as connection:
            connection.executemany(
                """
                INSERT INTO client_bonus_balances (
                    store_id,
                    client_id,
                    balance,
                    updated_at
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT (store_id, client_id)
                DO UPDATE SET
                    balance = excluded.balance,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        str(balance.store_id),
                        str(balance.client_id),
                        str(balance.balance),
                        balance.updated_at.isoformat(),
                    )
                    for balance in balances
                ],
            )

    def get_by_store(self, store_id: UUID) -> list[ClientBonusBalance]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT store_id, client_id, balance, updated_at
                FROM client_bonus_balances
                WHERE store_id = ?
                ORDER BY client_id
                """,
                (str(store_id),),
            ).fetchall()

        return [
            ClientBonusBalance(
                store_id=UUID(row[0]),
                client_id=UUID(row[1]),
                balance=Decimal(row[2]),
                updated_at=datetime.fromisoformat(row[3]),
            )
            for row in rows
        ]
