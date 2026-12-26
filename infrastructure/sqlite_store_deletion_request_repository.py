import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.store_deletion_request_repository import (
    StoreDeletionRequestRepository,
)
from application.unit_of_work import UnitOfWork
from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus


class SQLiteStoreDeletionRequestRepository(StoreDeletionRequestRepository):
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("BEGIN IMMEDIATE")

            table = connection.execute("""
                SELECT sql
                FROM sqlite_master
                WHERE type = 'table'
                  AND name = 'store_deletion_requests'
                """).fetchone()

            if table is None:
                connection.execute("""
                    CREATE TABLE store_deletion_requests (
                        id TEXT PRIMARY KEY,
                        operation_id TEXT NOT NULL UNIQUE,
                        store_id TEXT NOT NULL,
                        email TEXT NOT NULL,
                        challenge_hash TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        failed_attempts INTEGER NOT NULL DEFAULT 0
                            CHECK (failed_attempts >= 0),
                        status TEXT NOT NULL
                            CHECK (status IN (
                                'pending', 'confirmed', 'completed',
                                'expired', 'locked'
                            )),
                        confirmed_at TEXT
                    )
                """)
            elif "'completed'" not in table[0].lower():
                connection.execute("""
                    CREATE TABLE store_deletion_requests_new (
                        id TEXT PRIMARY KEY,
                        operation_id TEXT NOT NULL UNIQUE,
                        store_id TEXT NOT NULL,
                        email TEXT NOT NULL,
                        challenge_hash TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        failed_attempts INTEGER NOT NULL DEFAULT 0
                            CHECK (failed_attempts >= 0),
                        status TEXT NOT NULL
                            CHECK (status IN (
                                'pending', 'confirmed', 'completed',
                                'expired', 'locked'
                            )),
                        confirmed_at TEXT
                    )
                """)
                connection.execute("""
                    INSERT INTO store_deletion_requests_new (
                        id, operation_id, store_id, email, challenge_hash,
                        expires_at, created_at, failed_attempts, status,
                        confirmed_at
                    )
                    SELECT
                        id, operation_id, store_id, email, challenge_hash,
                        expires_at, created_at, failed_attempts, status,
                        confirmed_at
                    FROM store_deletion_requests
                """)
                connection.execute("DROP TABLE store_deletion_requests")
                connection.execute("""
                    ALTER TABLE store_deletion_requests_new
                    RENAME TO store_deletion_requests
                """)

            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_store_deletion_one_pending_per_store
                ON store_deletion_requests(store_id)
                WHERE status = 'pending'
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_store_deletion_email_status
                ON store_deletion_requests(email, status, created_at)
            """)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self.unit_of_work is not None:
            active_connection = self.unit_of_work.connection
            if active_connection is not None:
                yield cast(sqlite3.Connection, active_connection)
                return

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            yield connection

    def save(self, request: StoreDeletionRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO store_deletion_requests (
                    id, operation_id, store_id, email, challenge_hash,
                    expires_at, created_at, failed_attempts, status,
                    confirmed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._to_values(request),
            )

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> StoreDeletionRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id, email, challenge_hash,
                       expires_at, created_at, failed_attempts, status,
                       confirmed_at
                FROM store_deletion_requests
                WHERE operation_id = ?
                """,
                (str(operation_id),),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> StoreDeletionRequest | None:
        return self._get_by_store_id_and_status(
            store_id,
            StoreDeletionStatus.PENDING,
        )

    def get_confirmed_by_store_id(
        self,
        store_id: UUID,
    ) -> StoreDeletionRequest | None:
        return self._get_by_store_id_and_status(
            store_id,
            StoreDeletionStatus.CONFIRMED,
        )

    def _get_by_store_id_and_status(
        self,
        store_id: UUID,
        status: StoreDeletionStatus,
    ) -> StoreDeletionRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id, email, challenge_hash,
                       expires_at, created_at, failed_attempts, status,
                       confirmed_at
                FROM store_deletion_requests
                WHERE store_id = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (str(store_id), status.value),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_pending_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None:
        return self._get_by_email_and_status(
            email,
            StoreDeletionStatus.PENDING,
        )

    def get_confirmed_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None:
        return self._get_by_email_and_status(
            email,
            StoreDeletionStatus.CONFIRMED,
        )

    def get_completed_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None:
        return self._get_by_email_and_status(
            email,
            StoreDeletionStatus.COMPLETED,
        )

    def _get_by_email_and_status(
        self,
        email: str,
        status: StoreDeletionStatus,
    ) -> StoreDeletionRequest | None:
        normalized_email = email.strip().lower()

        if not normalized_email:
            return None

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id, email, challenge_hash,
                       expires_at, created_at, failed_attempts, status,
                       confirmed_at
                FROM store_deletion_requests
                WHERE email = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (normalized_email, status.value),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def update(self, request: StoreDeletionRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE store_deletion_requests
                SET email = ?,
                    challenge_hash = ?,
                    expires_at = ?,
                    failed_attempts = ?,
                    status = ?,
                    confirmed_at = ?
                WHERE id = ?
                """,
                (
                    request.email,
                    request.challenge_hash,
                    self._serialize_datetime(request.expires_at),
                    request.failed_attempts,
                    request.status.value,
                    (
                        self._serialize_datetime(request.confirmed_at)
                        if request.confirmed_at is not None
                        else None
                    ),
                    str(request.id),
                ),
            )

    @classmethod
    def _to_values(cls, request: StoreDeletionRequest) -> tuple:
        return (
            str(request.id),
            str(request.operation_id),
            str(request.store_id),
            request.email,
            request.challenge_hash,
            cls._serialize_datetime(request.expires_at),
            cls._serialize_datetime(request.created_at),
            request.failed_attempts,
            request.status.value,
            (
                cls._serialize_datetime(request.confirmed_at)
                if request.confirmed_at is not None
                else None
            ),
        )

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _to_request(row: tuple) -> StoreDeletionRequest:
        return StoreDeletionRequest(
            id=UUID(row[0]),
            operation_id=UUID(row[1]),
            store_id=UUID(row[2]),
            email=row[3],
            challenge_hash=row[4],
            expires_at=datetime.fromisoformat(row[5]),
            created_at=datetime.fromisoformat(row[6]),
            failed_attempts=row[7],
            status=StoreDeletionStatus(row[8]),
            confirmed_at=(
                datetime.fromisoformat(row[9]) if row[9] is not None else None
            ),
        )
