import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.bonus_calculation_repository import (
    BonusCalculationRepository,
)
from application.unit_of_work import UnitOfWork
from domain.bonus_calculation import BonusCalculation


class SQLiteBonusCalculationRepository(BonusCalculationRepository):
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS bonus_calculations (
                    id TEXT PRIMARY KEY,
                    store_id TEXT NOT NULL,
                    idempotency_key TEXT,
                    request_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (store_id, idempotency_key)
                )
                """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_bonus_calculations_store_id
                ON bonus_calculations (store_id)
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

    def save(self, calculation: BonusCalculation) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO bonus_calculations (
                    id,
                    store_id,
                    idempotency_key,
                    request_hash,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    str(calculation.id),
                    str(calculation.store_id),
                    calculation.idempotency_key,
                    calculation.request_hash,
                    calculation.created_at.isoformat(),
                ),
            )

    def get_by_idempotency_key(
        self,
        store_id: UUID,
        idempotency_key: str,
    ) -> BonusCalculation | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, store_id, idempotency_key, request_hash, created_at
                FROM bonus_calculations
                WHERE store_id = ? AND idempotency_key = ?
                """,
                (str(store_id), idempotency_key),
            ).fetchone()

        return self._to_calculation(row) if row is not None else None

    @staticmethod
    def _to_calculation(row: tuple) -> BonusCalculation:
        return BonusCalculation(
            id=UUID(row[0]),
            store_id=UUID(row[1]),
            idempotency_key=row[2],
            request_hash=row[3],
            created_at=datetime.fromisoformat(row[4]),
        )
