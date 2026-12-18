import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from application.email_outbox_repository import EmailOutboxRepository
from application.unit_of_work import UnitOfWork
from domain.email_outbox_message import (
    PROCESSING_TIMEOUT,
    EmailOutboxMessage,
)
from domain.email_outbox_status import EmailOutboxStatus


class SQLiteEmailOutboxRepository(EmailOutboxRepository):
    def __init__(
        self,
        database_path: str | Path,
        unit_of_work: UnitOfWork | None = None,
    ):
        self.database_path = str(database_path)
        self.unit_of_work = unit_of_work

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS email_outbox (
                    id TEXT PRIMARY KEY,
                    recipient_email TEXT NOT NULL,
                    encrypted_payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    next_attempt_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (attempts >= 0),
                    status TEXT NOT NULL,
                    sent_at TEXT,
                    last_error_code TEXT,
                    claimed_at TEXT
                )
            """)

            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(email_outbox)"
                ).fetchall()
            }

            if "claimed_at" not in columns:
                connection.execute(
                    "ALTER TABLE email_outbox ADD COLUMN claimed_at TEXT"
                )

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_email_outbox_due
                ON email_outbox(status, next_attempt_at)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_email_outbox_recipient_sent
                ON email_outbox(recipient_email, sent_at)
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

    @contextmanager
    def _write_transaction(self) -> Iterator[sqlite3.Connection]:
        if self.unit_of_work is not None:
            active_connection = self.unit_of_work.connection

            if active_connection is not None:
                yield cast(sqlite3.Connection, active_connection)
                return

            with self.unit_of_work.transaction() as connection:
                yield cast(sqlite3.Connection, connection)
            return

        with closing(sqlite3.connect(self.database_path)) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def save(self, message: EmailOutboxMessage) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO email_outbox (
                    id,
                    recipient_email,
                    encrypted_payload,
                    created_at,
                    next_attempt_at,
                    attempts,
                    status,
                    sent_at,
                    last_error_code,
                    claimed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(message.id),
                    message.recipient_email,
                    message.encrypted_payload,
                    self._serialize_datetime(message.created_at),
                    self._serialize_datetime(message.next_attempt_at),
                    message.attempts,
                    message.status.value,
                    (
                        self._serialize_datetime(message.sent_at)
                        if message.sent_at is not None
                        else None
                    ),
                    message.last_error_code,
                    (
                        self._serialize_datetime(message.claimed_at)
                        if message.claimed_at is not None
                        else None
                    ),
                ),
            )

    def get_by_id(self, message_id: UUID) -> EmailOutboxMessage | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    recipient_email,
                    encrypted_payload,
                    created_at,
                    next_attempt_at,
                    attempts,
                    status,
                    sent_at,
                    last_error_code,
                    claimed_at
                FROM email_outbox
                WHERE id = ?
                """,
                (str(message_id),),
            ).fetchone()

        return self._to_message(row) if row is not None else None

    def get_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        if limit <= 0:
            return []

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    recipient_email,
                    encrypted_payload,
                    created_at,
                    next_attempt_at,
                    attempts,
                    status,
                    sent_at,
                    last_error_code,
                    claimed_at
                FROM email_outbox
                WHERE status = ? AND next_attempt_at <= ?
                ORDER BY next_attempt_at, created_at, id
                LIMIT ?
                """,
                (
                    EmailOutboxStatus.PENDING.value,
                    self._serialize_datetime(now),
                    limit,
                ),
            ).fetchall()

        return [self._to_message(row) for row in rows]

    def claim_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        if limit <= 0:
            return []

        claimed_messages = []

        with self._write_transaction() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    recipient_email,
                    encrypted_payload,
                    created_at,
                    next_attempt_at,
                    attempts,
                    status,
                    sent_at,
                    last_error_code,
                    claimed_at
                FROM email_outbox
                WHERE status = ?
                    AND next_attempt_at <= ?
                ORDER BY next_attempt_at, created_at, id
                LIMIT ?
                """,
                (
                    EmailOutboxStatus.PENDING.value,
                    self._serialize_datetime(now),
                    limit,
                ),
            ).fetchall()

            for row in rows:
                message = self._to_message(row)
                claimed = message.claim(now)

                if claimed == message:
                    continue

                if claimed.claimed_at is None:
                    raise RuntimeError("Claimed email message has no claim timestamp")

                cursor = connection.execute(
                    """
                    UPDATE email_outbox
                    SET attempts = ?, status = ?, claimed_at = ?
                    WHERE id = ?
                        AND status = ?
                        AND attempts = ?
                    """,
                    (
                        claimed.attempts,
                        claimed.status.value,
                        self._serialize_datetime(claimed.claimed_at),
                        str(claimed.id),
                        EmailOutboxStatus.PENDING.value,
                        message.attempts,
                    ),
                )

                if cursor.rowcount == 1:
                    claimed_messages.append(claimed)

        return claimed_messages

    def get_stale_processing(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        if limit <= 0:
            return []

        cutoff = now - PROCESSING_TIMEOUT

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    recipient_email,
                    encrypted_payload,
                    created_at,
                    next_attempt_at,
                    attempts,
                    status,
                    sent_at,
                    last_error_code,
                    claimed_at
                FROM email_outbox
                WHERE status = ?
                    AND claimed_at IS NOT NULL
                    AND claimed_at <= ?
                ORDER BY claimed_at, created_at, id
                LIMIT ?
                """,
                (
                    EmailOutboxStatus.PROCESSING.value,
                    self._serialize_datetime(cutoff),
                    limit,
                ),
            ).fetchall()

        return [self._to_message(row) for row in rows]

    def update(
        self,
        message: EmailOutboxMessage,
        expected_claimed_at: datetime,
        expected_attempts: int,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE email_outbox
                SET
                    recipient_email = ?,
                    encrypted_payload = ?,
                    next_attempt_at = ?,
                    attempts = ?,
                    status = ?,
                    sent_at = ?,
                    last_error_code = ?,
                    claimed_at = ?
                WHERE id = ?
                    AND status = ?
                    AND attempts = ?
                    AND claimed_at = ?
                """,
                (
                    message.recipient_email,
                    message.encrypted_payload,
                    self._serialize_datetime(message.next_attempt_at),
                    message.attempts,
                    message.status.value,
                    (
                        self._serialize_datetime(message.sent_at)
                        if message.sent_at is not None
                        else None
                    ),
                    message.last_error_code,
                    (
                        self._serialize_datetime(message.claimed_at)
                        if message.claimed_at is not None
                        else None
                    ),
                    str(message.id),
                    EmailOutboxStatus.PROCESSING.value,
                    expected_attempts,
                    self._serialize_datetime(expected_claimed_at),
                ),
            )

    def count_sent_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*)
                FROM email_outbox
                WHERE recipient_email = ?
                    AND status = ?
                    AND sent_at >= ?
                """,
                (
                    recipient_email,
                    EmailOutboxStatus.SENT.value,
                    self._serialize_datetime(since),
                ),
            ).fetchone()

        return int(row[0])

    def get_latest_sent_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT sent_at
                FROM email_outbox
                WHERE recipient_email = ?
                    AND status = ?
                    AND sent_at IS NOT NULL
                ORDER BY sent_at DESC
                LIMIT 1
                """,
                (
                    recipient_email,
                    EmailOutboxStatus.SENT.value,
                ),
            ).fetchone()

        if row is None:
            return None

        return datetime.fromisoformat(row[0])

    def count_created_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*)
                FROM email_outbox
                WHERE recipient_email = ?
                    AND created_at >= ?
                """,
                (
                    recipient_email,
                    self._serialize_datetime(since),
                ),
            ).fetchone()

        return int(row[0])

    def get_latest_created_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT created_at
                FROM email_outbox
                WHERE recipient_email = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (recipient_email,),
            ).fetchone()

        if row is None:
            return None

        return datetime.fromisoformat(row[0])

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _to_message(row: tuple) -> EmailOutboxMessage:
        return EmailOutboxMessage(
            id=UUID(row[0]),
            recipient_email=row[1],
            encrypted_payload=row[2],
            created_at=datetime.fromisoformat(row[3]),
            next_attempt_at=datetime.fromisoformat(row[4]),
            attempts=row[5],
            status=EmailOutboxStatus(row[6]),
            sent_at=(datetime.fromisoformat(row[7]) if row[7] is not None else None),
            last_error_code=row[8],
            claimed_at=(datetime.fromisoformat(row[9]) if row[9] is not None else None),
        )
