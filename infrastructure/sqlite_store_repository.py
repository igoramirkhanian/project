import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.unit_of_work import UnitOfWork
from domain.store import Store
from domain.store_status import StoreStatus


class SQLiteStoreRepository:
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stores (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE,
                    phone TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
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

    def save(self, store: Store) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO stores (
                    id, name, email, phone, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(store.id),
                    store.name,
                    store.email,
                    store.phone,
                    store.status.value,
                    store.created_at.isoformat(),
                ),
            )

    def get_by_id(self, store_id: UUID) -> Store | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, name, email, phone, status, created_at
                FROM stores
                WHERE id = ?
                """,
                (str(store_id),),
            ).fetchone()

        return self._to_store(row) if row is not None else None

    def get_by_email(self, email: str) -> Store | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, name, email, phone, status, created_at
                FROM stores
                WHERE email = ?
                """,
                (email,),
            ).fetchone()

        return self._to_store(row) if row is not None else None

    def update(self, store: Store) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE stores
                SET name = ?, email = ?, phone = ?, status = ?
                WHERE id = ?
                """,
                (
                    store.name,
                    store.email,
                    store.phone,
                    store.status.value,
                    str(store.id),
                ),
            )

    @staticmethod
    def _to_store(row: tuple) -> Store:
        return Store(
            id=UUID(row[0]),
            name=row[1],
            email=row[2],
            phone=row[3],
            status=StoreStatus(row[4]),
            created_at=datetime.fromisoformat(row[5]),
        )
