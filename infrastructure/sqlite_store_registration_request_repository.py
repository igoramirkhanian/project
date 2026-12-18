import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.unit_of_work import UnitOfWork
from domain.registration_status import RegistrationStatus
from domain.store_registration_request import StoreRegistrationRequest


class SQLiteStoreRegistrationRequestRepository(StoreRegistrationRequestRepository):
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
                CREATE TABLE IF NOT EXISTS store_registration_requests (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT,
                    token_hash TEXT NOT NULL UNIQUE,
                    token_expires_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK (status IN ('pending', 'verified', 'expired')),
                    failed_attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (failed_attempts BETWEEN 0 AND 10),
                    created_at TEXT NOT NULL,
                    verified_at TEXT,
                    store_id TEXT,
                    FOREIGN KEY (store_id) REFERENCES stores(id)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_store_registration_requests_email_status
                ON store_registration_requests(email, status)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_store_registration_requests_expires_at
                ON store_registration_requests(expires_at)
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

    def save(self, request: StoreRegistrationRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO store_registration_requests (
                    id,
                    name,
                    email,
                    phone,
                    token_hash,
                    token_expires_at,
                    expires_at,
                    status,
                    failed_attempts,
                    created_at,
                    verified_at,
                    store_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._to_values(request),
            )

    def get_by_id(self, request_id: UUID) -> StoreRegistrationRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    id, name, email, phone, token_hash,
                    token_expires_at, expires_at, status,
                    failed_attempts, created_at, verified_at, store_id
                FROM store_registration_requests
                WHERE id = ?
                """,
                (str(request_id),),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_pending_by_email(
        self,
        email: str,
    ) -> StoreRegistrationRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    id, name, email, phone, token_hash,
                    token_expires_at, expires_at, status,
                    failed_attempts, created_at, verified_at, store_id
                FROM store_registration_requests
                WHERE email = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (email, RegistrationStatus.PENDING.value),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_by_token_hash(
        self,
        token_hash: str,
    ) -> StoreRegistrationRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    id, name, email, phone, token_hash,
                    token_expires_at, expires_at, status,
                    failed_attempts, created_at, verified_at, store_id
                FROM store_registration_requests
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def update(self, request: StoreRegistrationRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE store_registration_requests
                SET
                    name = ?,
                    email = ?,
                    phone = ?,
                    token_hash = ?,
                    token_expires_at = ?,
                    expires_at = ?,
                    status = ?,
                    failed_attempts = ?,
                    verified_at = ?,
                    store_id = ?
                WHERE id = ?
                """,
                (
                    request.name,
                    request.email,
                    request.phone,
                    request.token_hash,
                    self._serialize_datetime(request.token_expires_at),
                    self._serialize_datetime(request.expires_at),
                    request.status.value,
                    request.failed_attempts,
                    (
                        self._serialize_datetime(request.verified_at)
                        if request.verified_at is not None
                        else None
                    ),
                    (str(request.store_id) if request.store_id is not None else None),
                    str(request.id),
                ),
            )

    @classmethod
    def _to_values(
        cls,
        request: StoreRegistrationRequest,
    ) -> tuple:
        return (
            str(request.id),
            request.name,
            request.email,
            request.phone,
            request.token_hash,
            cls._serialize_datetime(request.token_expires_at),
            cls._serialize_datetime(request.expires_at),
            request.status.value,
            request.failed_attempts,
            cls._serialize_datetime(request.created_at),
            (
                cls._serialize_datetime(request.verified_at)
                if request.verified_at is not None
                else None
            ),
            str(request.store_id) if request.store_id is not None else None,
        )

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _to_request(row: tuple) -> StoreRegistrationRequest:
        return StoreRegistrationRequest(
            id=UUID(row[0]),
            name=row[1],
            email=row[2],
            phone=row[3],
            token_hash=row[4],
            token_expires_at=datetime.fromisoformat(row[5]),
            expires_at=datetime.fromisoformat(row[6]),
            status=RegistrationStatus(row[7]),
            failed_attempts=row[8],
            created_at=datetime.fromisoformat(row[9]),
            verified_at=(
                datetime.fromisoformat(row[10]) if row[10] is not None else None
            ),
            store_id=UUID(row[11]) if row[11] is not None else None,
        )
