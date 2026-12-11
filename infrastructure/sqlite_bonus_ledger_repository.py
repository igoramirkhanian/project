import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import cast
from uuid import UUID

from application.bonus_ledger_repository import BonusLedgerRepository
from application.unit_of_work import UnitOfWork
from domain.bonus_ledger_entry import BonusLedgerEntry
from domain.bonus_operation_type import BonusOperationType


class SQLiteBonusLedgerRepository(BonusLedgerRepository):
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS bonus_ledger (
                    id TEXT PRIMARY KEY,
                    calculation_id TEXT NOT NULL,
                    store_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    bonus_delta TEXT NOT NULL,
                    operation_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (calculation_id, store_id, client_id)
                )
                """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_bonus_ledger_store_created_at
                ON bonus_ledger (store_id, created_at)
                """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS bonus_ledger_metadata (
                    store_id TEXT PRIMARY KEY,
                    initialized_at TEXT NOT NULL
                )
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

    def save_many(self, entries: list[BonusLedgerEntry]) -> None:
        if not entries:
            return

        with self._connection() as connection:
            connection.executemany(
                """
                INSERT INTO bonus_ledger (
                    id,
                    calculation_id,
                    store_id,
                    client_id,
                    bonus_delta,
                    operation_type,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        str(entry.id),
                        str(entry.calculation_id),
                        str(entry.store_id),
                        str(entry.client_id),
                        str(entry.bonus_delta),
                        entry.operation_type.value,
                        entry.created_at.isoformat(),
                    )
                    for entry in entries
                ],
            )

    def get_by_store(self, store_id: UUID) -> list[BonusLedgerEntry]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    calculation_id,
                    store_id,
                    client_id,
                    bonus_delta,
                    operation_type,
                    created_at
                FROM bonus_ledger
                WHERE store_id = ?
                ORDER BY created_at, rowid
                """,
                (str(store_id),),
            ).fetchall()

        return [
            BonusLedgerEntry(
                id=UUID(row[0]),
                calculation_id=UUID(row[1]),
                store_id=UUID(row[2]),
                client_id=UUID(row[3]),
                bonus_delta=Decimal(row[4]),
                operation_type=BonusOperationType(row[5]),
                created_at=datetime.fromisoformat(row[6]),
            )
            for row in rows
        ]

    def is_store_initialized(self, store_id: UUID) -> bool:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM bonus_ledger_metadata
                WHERE store_id = ?
                """,
                (str(store_id),),
            ).fetchone()

        return row is not None

    def mark_store_initialized(self, store_id: UUID) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO bonus_ledger_metadata (
                    store_id,
                    initialized_at
                )
                VALUES (?, ?)
                """,
                (str(store_id), datetime.now().astimezone().isoformat()),
            )
