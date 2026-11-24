import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.unit_of_work import UnitOfWork
from domain.store_credential import StoreCredential


class SQLiteStoreCredentialRepository:
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS store_credentials (
                    id TEXT PRIMARY KEY,
                    store_id TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    FOREIGN KEY (store_id) REFERENCES stores(id)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_store_credentials_store_id
                ON store_credentials(store_id)
            """)
            connection.commit()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self.unit_of_work is not None:
            active_connection = self.unit_of_work.connection

            if active_connection is not None:
                connection = cast(sqlite3.Connection, active_connection)
                connection.execute("PRAGMA foreign_keys = ON")
                yield connection
                return

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    def save(self, credential: StoreCredential) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO store_credentials (
                    id, store_id, key_hash, created_at, revoked_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    str(credential.id),
                    str(credential.store_id),
                    credential.key_hash,
                    credential.created_at.isoformat(),
                    (
                        credential.revoked_at.isoformat()
                        if credential.revoked_at is not None
                        else None
                    ),
                ),
            )

    def get_by_id(self, credential_id: UUID) -> StoreCredential | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, store_id, key_hash, created_at, revoked_at
                FROM store_credentials
                WHERE id = ?
                """,
                (str(credential_id),),
            ).fetchone()

        return self._to_credential(row) if row is not None else None

    def get_by_key_hash(self, key_hash: str) -> StoreCredential | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, store_id, key_hash, created_at, revoked_at
                FROM store_credentials
                WHERE key_hash = ?
                """,
                (key_hash,),
            ).fetchone()

        return self._to_credential(row) if row is not None else None

    def get_by_store_id(self, store_id: UUID) -> list[StoreCredential]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, store_id, key_hash, created_at, revoked_at
                FROM store_credentials
                WHERE store_id = ?
                ORDER BY created_at, id
                """,
                (str(store_id),),
            ).fetchall()

        return [self._to_credential(row) for row in rows]

    def update(self, credential: StoreCredential) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE store_credentials
                SET store_id = ?, key_hash = ?, revoked_at = ?
                WHERE id = ?
                """,
                (
                    str(credential.store_id),
                    credential.key_hash,
                    (
                        credential.revoked_at.isoformat()
                        if credential.revoked_at is not None
                        else None
                    ),
                    str(credential.id),
                ),
            )

    @staticmethod
    def _to_credential(row: tuple) -> StoreCredential:
        return StoreCredential(
            id=UUID(row[0]),
            store_id=UUID(row[1]),
            key_hash=row[2],
            created_at=datetime.fromisoformat(row[3]),
            revoked_at=(datetime.fromisoformat(row[4]) if row[4] is not None else None),
        )
