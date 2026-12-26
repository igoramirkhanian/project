import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.unit_of_work import UnitOfWork
from domain.credential_rotation_request import CredentialRotationRequest
from domain.credential_rotation_status import CredentialRotationStatus


class SQLiteCredentialRotationRepository:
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
                CREATE TABLE IF NOT EXISTS credential_rotation_requests (
                    id TEXT PRIMARY KEY,
                    operation_id TEXT NOT NULL UNIQUE,
                    store_id TEXT NOT NULL,
                    new_key_hash TEXT NOT NULL,
                    challenge_hash TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    failed_attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (failed_attempts >= 0),
                    status TEXT NOT NULL
                        CHECK (status IN (
                            'pending', 'completed', 'expired', 'locked'
                        )),
                    completed_at TEXT,
                    FOREIGN KEY (store_id) REFERENCES stores(id)
                )
            """)
            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_credential_rotation_one_pending_per_store
                ON credential_rotation_requests(store_id)
                WHERE status = 'pending'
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

    def save(self, request: CredentialRotationRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO credential_rotation_requests (
                    id, operation_id, store_id, new_key_hash,
                    challenge_hash, expires_at, created_at,
                    failed_attempts, status, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._to_values(request),
            )

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> CredentialRotationRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id, new_key_hash,
                       challenge_hash, expires_at, created_at,
                       failed_attempts, status, completed_at
                FROM credential_rotation_requests
                WHERE operation_id = ?
                """,
                (str(operation_id),),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> CredentialRotationRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id, new_key_hash,
                       challenge_hash, expires_at, created_at,
                       failed_attempts, status, completed_at
                FROM credential_rotation_requests
                WHERE store_id = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (str(store_id), CredentialRotationStatus.PENDING.value),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def update(self, request: CredentialRotationRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE credential_rotation_requests
                SET new_key_hash = ?,
                    challenge_hash = ?,
                    expires_at = ?,
                    failed_attempts = ?,
                    status = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
                    request.new_key_hash,
                    request.challenge_hash,
                    self._serialize_datetime(request.expires_at),
                    request.failed_attempts,
                    request.status.value,
                    (
                        self._serialize_datetime(request.completed_at)
                        if request.completed_at is not None
                        else None
                    ),
                    str(request.id),
                ),
            )

    @classmethod
    def _to_values(cls, request: CredentialRotationRequest) -> tuple:
        return (
            str(request.id),
            str(request.operation_id),
            str(request.store_id),
            request.new_key_hash,
            request.challenge_hash,
            cls._serialize_datetime(request.expires_at),
            cls._serialize_datetime(request.created_at),
            request.failed_attempts,
            request.status.value,
            (
                cls._serialize_datetime(request.completed_at)
                if request.completed_at is not None
                else None
            ),
        )

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _to_request(row: tuple) -> CredentialRotationRequest:
        return CredentialRotationRequest(
            id=UUID(row[0]),
            operation_id=UUID(row[1]),
            store_id=UUID(row[2]),
            new_key_hash=row[3],
            challenge_hash=row[4],
            expires_at=datetime.fromisoformat(row[5]),
            created_at=datetime.fromisoformat(row[6]),
            failed_attempts=row[7],
            status=CredentialRotationStatus(row[8]),
            completed_at=(
                datetime.fromisoformat(row[9]) if row[9] is not None else None
            ),
        )
