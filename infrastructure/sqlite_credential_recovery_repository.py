import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.unit_of_work import UnitOfWork
from domain.credential_recovery_request import CredentialRecoveryRequest
from domain.credential_recovery_status import CredentialRecoveryStatus


class SQLiteCredentialRecoveryRepository:
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("PRAGMA foreign_keys = OFF")

            try:
                connection.execute("BEGIN IMMEDIATE")

                table = connection.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                      AND name = 'credential_recovery_requests'
                    """).fetchone()

                if table is None:
                    self._create_table(
                        connection,
                        "credential_recovery_requests",
                    )
                else:
                    columns = connection.execute(
                        "PRAGMA table_info(credential_recovery_requests)"
                    ).fetchall()

                    new_key_hash = next(
                        (column for column in columns if column[1] == "new_key_hash"),
                        None,
                    )

                    if new_key_hash is None:
                        raise RuntimeError("Recovery table has no new_key_hash column.")

                    if new_key_hash[3] == 1:
                        self._migrate_nullable_new_key_hash(connection)

                connection.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS
                    idx_credential_recovery_one_pending_per_store
                    ON credential_recovery_requests(store_id)
                    WHERE status = 'pending'
                """)

                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.execute("PRAGMA foreign_keys = ON")

    @staticmethod
    def _create_table(
        connection: sqlite3.Connection,
        table_name: str,
    ) -> None:
        if table_name not in {
            "credential_recovery_requests",
            "credential_recovery_requests_new",
        }:
            raise ValueError("Unsupported recovery table name.")

        connection.execute(f"""
            CREATE TABLE {table_name} (
                id TEXT PRIMARY KEY,
                operation_id TEXT NOT NULL UNIQUE,
                store_id TEXT NOT NULL,
                new_key_hash TEXT,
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

    @classmethod
    def _migrate_nullable_new_key_hash(
        cls,
        connection: sqlite3.Connection,
    ) -> None:
        cls._create_table(
            connection,
            "credential_recovery_requests_new",
        )

        connection.execute("""
            INSERT INTO credential_recovery_requests_new (
                id,
                operation_id,
                store_id,
                new_key_hash,
                challenge_hash,
                expires_at,
                created_at,
                failed_attempts,
                status,
                completed_at
            )
            SELECT
                id,
                operation_id,
                store_id,
                new_key_hash,
                challenge_hash,
                expires_at,
                created_at,
                failed_attempts,
                status,
                completed_at
            FROM credential_recovery_requests
        """)

        connection.execute("DROP TABLE credential_recovery_requests")
        connection.execute("""
            ALTER TABLE credential_recovery_requests_new
            RENAME TO credential_recovery_requests
        """)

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

    def save(self, request: CredentialRecoveryRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO credential_recovery_requests (
                    id, operation_id, store_id, new_key_hash,
                    challenge_hash, expires_at, created_at,
                    failed_attempts, status, completed_at
                )
                VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
                """,
                self._to_values(request),
            )

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> CredentialRecoveryRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id,
                       challenge_hash, expires_at, created_at,
                       failed_attempts, status, completed_at
                FROM credential_recovery_requests
                WHERE operation_id = ?
                """,
                (str(operation_id),),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> CredentialRecoveryRequest | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT id, operation_id, store_id,
                       challenge_hash, expires_at, created_at,
                       failed_attempts, status, completed_at
                FROM credential_recovery_requests
                WHERE store_id = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (str(store_id), CredentialRecoveryStatus.PENDING.value),
            ).fetchone()

        return self._to_request(row) if row is not None else None

    def update(self, request: CredentialRecoveryRequest) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE credential_recovery_requests
                SET challenge_hash = ?,
                    expires_at = ?,
                    failed_attempts = ?,
                    status = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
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
    def _to_values(cls, request: CredentialRecoveryRequest) -> tuple:
        return (
            str(request.id),
            str(request.operation_id),
            str(request.store_id),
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
    def _to_request(row: tuple) -> CredentialRecoveryRequest:
        return CredentialRecoveryRequest(
            id=UUID(row[0]),
            operation_id=UUID(row[1]),
            store_id=UUID(row[2]),
            challenge_hash=row[3],
            expires_at=datetime.fromisoformat(row[4]),
            created_at=datetime.fromisoformat(row[5]),
            failed_attempts=row[6],
            status=CredentialRecoveryStatus(row[7]),
            completed_at=(
                datetime.fromisoformat(row[8]) if row[8] is not None else None
            ),
        )
