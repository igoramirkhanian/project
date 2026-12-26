from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from domain.email_outbox_message import (
    PROCESSING_TIMEOUT,
    EmailOutboxMessage,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def create_message(
    now: datetime | None = None,
) -> EmailOutboxMessage:
    created_at = now or datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    return EmailOutboxMessage.create(
        recipient_email="store@example.com",
        encrypted_payload="encrypted-content",
        now=created_at,
    )


def test_save_and_get_by_id(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    message = create_message()

    repository.save(message)

    assert repository.get_by_id(message.id) == message


def test_get_by_id_returns_none_for_unknown_message(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")

    from uuid import uuid4

    assert repository.get_by_id(uuid4()) is None


def test_get_due_returns_only_pending_messages_ready_for_sending(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    due_message = create_message(now)
    future_message = create_message(now + timedelta(minutes=5))

    attempted = create_message(now)
    attempted = attempted.claim(now)
    sent_message = attempted.mark_sent(now)

    repository.save(due_message)
    repository.save(future_message)
    repository.save(sent_message)

    assert repository.get_due(now, 10) == [due_message]


def test_claim_due_claims_only_ready_pending_messages(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    due_message = create_message(now)
    future_message = create_message(now + timedelta(minutes=5))

    attempted = create_message(now)
    attempted = attempted.claim(now)
    sent_message = attempted.mark_sent(now)

    repository.save(due_message)
    repository.save(future_message)
    repository.save(sent_message)

    claimed = repository.claim_due(now, 10)

    assert len(claimed) == 1
    assert claimed[0].id == due_message.id
    assert claimed[0].status.value == "processing"
    assert claimed[0].attempts == 1
    assert claimed[0].claimed_at == now

    stored = repository.get_by_id(due_message.id)
    assert stored == claimed[0]


def test_claim_due_respects_limit_and_order(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    first = create_message(now)
    second = create_message(now + timedelta(seconds=1))
    third = create_message(now + timedelta(seconds=2))

    repository.save(third)
    repository.save(first)
    repository.save(second)

    claimed = repository.claim_due(now + timedelta(seconds=2), 2)

    assert [message.id for message in claimed] == [
        first.id,
        second.id,
    ]

    assert repository.get_by_id(third.id) == third


def test_claim_due_does_not_claim_same_message_twice(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = create_message(now)
    repository.save(message)

    first_claim = repository.claim_due(now, 10)

    second_claim = repository.claim_due(now, 10)

    assert len(first_claim) == 1
    assert second_claim == []

    stored = repository.get_by_id(message.id)
    assert stored == first_claim[0]
    assert stored is not None
    assert stored.attempts == 1


def test_get_due_respects_limit_and_order(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    first = create_message(now)
    second = create_message(now + timedelta(seconds=1))
    third = create_message(now + timedelta(seconds=2))

    repository.save(third)
    repository.save(first)
    repository.save(second)

    assert repository.get_due(now + timedelta(seconds=2), 2) == [
        first,
        second,
    ]


@pytest.mark.parametrize("limit", [0, -1])
def test_get_due_returns_empty_for_non_positive_limit(tmp_path, limit):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    repository.save(create_message())

    assert (
        repository.get_due(
            datetime(2026, 12, 11, 12, 0, tzinfo=UTC),
            limit,
        )
        == []
    )


def test_get_stale_processing_returns_expired_claims(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    stale = create_message(now - timedelta(minutes=2))
    stale = stale.claim(stale.created_at)

    fresh = create_message(now - timedelta(seconds=30))
    fresh = fresh.claim(fresh.created_at)

    repository.save(stale)
    repository.save(fresh)

    assert repository.get_stale_processing(now, 10) == [stale]


def test_get_stale_processing_includes_exact_timeout_boundary(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    message = create_message(now - PROCESSING_TIMEOUT)
    message = message.claim(message.created_at)

    repository.save(message)

    assert repository.get_stale_processing(now, 10) == [message]


def test_get_stale_processing_respects_limit_and_order(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    first = create_message(now - timedelta(minutes=3))
    first = first.claim(first.created_at)

    second = create_message(now - timedelta(minutes=2))
    second = second.claim(second.created_at)

    third = create_message(now - timedelta(minutes=1))
    third = third.claim(third.created_at)

    for message in (third, first, second):
        repository.save(message)

    assert repository.get_stale_processing(now, 2) == [
        first,
        second,
    ]


@pytest.mark.parametrize("limit", [0, -1])
def test_get_stale_processing_returns_empty_for_non_positive_limit(
    tmp_path,
    limit,
):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    message = create_message(now - timedelta(minutes=2))
    message = message.claim(message.created_at)
    repository.save(message)

    assert repository.get_stale_processing(now, limit) == []


def test_get_stale_processing_excludes_non_processing_messages(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    pending = create_message(now - timedelta(minutes=2))

    sent = create_message(now - timedelta(minutes=2))
    sent = sent.claim(sent.created_at)
    sent = sent.mark_sent(now - timedelta(minutes=1))

    repository.save(pending)
    repository.save(sent)

    assert repository.get_stale_processing(now, 10) == []


def test_update_changes_message_state(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    message = create_message()

    attempted = message.claim(message.created_at)
    assert attempted.claimed_at is not None
    repository.save(attempted)

    sent = attempted.mark_sent(message.created_at + timedelta(seconds=5))

    repository.update(
        sent,
        expected_claimed_at=attempted.claimed_at,
        expected_attempts=attempted.attempts,
    )

    assert repository.get_by_id(message.id) == sent


def test_update_ignores_stale_worker_after_message_was_reclaimed(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    message = create_message()

    first_claim = message.claim(message.created_at)
    assert first_claim.claimed_at is not None
    repository.save(first_claim)

    retry_time = message.created_at + PROCESSING_TIMEOUT
    released = first_claim.release_expired_claim(retry_time)
    second_claim = released.claim(retry_time)
    assert second_claim.claimed_at is not None

    with repository._connection() as connection:
        connection.execute(
            """
            UPDATE email_outbox
            SET
                attempts = ?,
                claimed_at = ?,
                status = ?,
                next_attempt_at = ?,
                last_error_code = ?
            WHERE id = ?
            """,
            (
                second_claim.attempts,
                repository._serialize_datetime(second_claim.claimed_at),
                second_claim.status.value,
                repository._serialize_datetime(second_claim.next_attempt_at),
                second_claim.last_error_code,
                str(message.id),
            ),
        )

    repository.update(
        first_claim.mark_sent(retry_time + timedelta(seconds=5)),
        expected_claimed_at=first_claim.claimed_at,
        expected_attempts=first_claim.attempts,
    )

    assert repository.get_by_id(message.id) == second_claim


def test_count_sent_since_counts_only_successful_recent_messages(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    old_message = create_message(now - timedelta(hours=2))
    old_message = old_message.claim(old_message.created_at)
    old_message = old_message.mark_sent(old_message.created_at)

    recent_message = create_message(now - timedelta(minutes=10))
    recent_message = recent_message.claim(recent_message.created_at)
    recent_message = recent_message.mark_sent(recent_message.created_at)

    pending_message = create_message(now)

    other_recipient = EmailOutboxMessage.create(
        recipient_email="other@example.com",
        encrypted_payload="encrypted-content",
        now=now,
    )
    other_recipient = other_recipient.claim(now)
    other_recipient = other_recipient.mark_sent(now)

    for message in (
        old_message,
        recent_message,
        pending_message,
        other_recipient,
    ):
        repository.save(message)

    assert (
        repository.count_sent_since(
            "store@example.com",
            now - timedelta(hours=1),
        )
        == 1
    )


def test_get_latest_sent_at_returns_latest_successful_send(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    first = create_message(now - timedelta(minutes=10))
    first = first.claim(first.created_at)
    first = first.mark_sent(first.created_at)

    second = create_message(now - timedelta(minutes=2))
    second = second.claim(second.created_at)
    second = second.mark_sent(second.created_at)

    repository.save(first)
    repository.save(second)

    assert repository.get_latest_sent_at("store@example.com") == second.sent_at


def test_get_latest_sent_at_returns_none_without_successful_send(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    repository.save(create_message())

    assert repository.get_latest_sent_at("store@example.com") is None


def test_claim_due_uses_existing_transaction_and_rolls_back(tmp_path):
    database_path = tmp_path / "outbox.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteEmailOutboxRepository(database_path, unit_of_work)
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = create_message(now)
    repository.save(message)

    with pytest.raises(ValueError), unit_of_work.transaction():
        claimed = repository.claim_due(now, 10)

        assert len(claimed) == 1
        assert claimed[0].status.value == "processing"

        raise ValueError("Test rollback")

    assert repository.get_by_id(message.id) == message


def test_claim_due_starts_and_commits_unit_of_work_transaction(tmp_path):
    database_path = tmp_path / "outbox.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteEmailOutboxRepository(database_path, unit_of_work)
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = create_message(now)
    repository.save(message)

    claimed = repository.claim_due(now, 10)

    assert len(claimed) == 1
    assert repository.get_by_id(message.id) == claimed[0]
    assert unit_of_work.connection is None


def test_repository_uses_shared_transaction_and_commits(tmp_path):
    database_path = tmp_path / "outbox.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteEmailOutboxRepository(database_path, unit_of_work)
    message = create_message()

    with unit_of_work.transaction():
        repository.save(message)
        assert repository.get_by_id(message.id) == message

    assert repository.get_by_id(message.id) == message


def test_repository_changes_are_rolled_back_with_transaction(tmp_path):
    database_path = tmp_path / "outbox.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteEmailOutboxRepository(database_path, unit_of_work)
    message = create_message()

    with pytest.raises(ValueError), unit_of_work.transaction():
        repository.save(message)
        raise ValueError("Test error")

    assert repository.get_by_id(message.id) is None


def test_repository_update_is_rolled_back_with_transaction(tmp_path):
    database_path = tmp_path / "outbox.db"
    unit_of_work = SQLiteUnitOfWork(database_path)
    repository = SQLiteEmailOutboxRepository(database_path, unit_of_work)
    message = create_message()
    repository.save(message)

    attempted = message.claim(message.created_at)
    assert attempted.claimed_at is not None
    sent = attempted.mark_sent(message.created_at)

    with pytest.raises(ValueError), unit_of_work.transaction():
        repository.update(
            sent,
            expected_claimed_at=attempted.claimed_at,
            expected_attempts=attempted.attempts,
        )
        raise ValueError("Test error")

    assert repository.get_by_id(message.id) == message


def test_count_created_since_counts_all_statuses(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    old_message = create_message(now - timedelta(hours=2))

    pending_message = create_message(now - timedelta(minutes=30))

    sent_message = create_message(now - timedelta(minutes=20))
    sent_message = sent_message.claim(sent_message.created_at)
    sent_message = sent_message.mark_sent(sent_message.created_at)

    failed_message = create_message(now - timedelta(minutes=10))
    for attempt in range(4):
        failed_message = failed_message.claim(failed_message.next_attempt_at)
        failed_message = failed_message.register_failure(
            failed_message.next_attempt_at,
            f"error-{attempt}",
        )

    other_recipient = EmailOutboxMessage.create(
        recipient_email="other@example.com",
        encrypted_payload="encrypted-content",
        now=now - timedelta(minutes=5),
    )

    for message in (
        old_message,
        pending_message,
        sent_message,
        failed_message,
        other_recipient,
    ):
        repository.save(message)

    assert (
        repository.count_created_since(
            "store@example.com",
            now - timedelta(hours=1),
        )
        == 3
    )


def test_get_latest_created_at_returns_latest_message_regardless_of_status(
    tmp_path,
):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    pending_message = create_message(now - timedelta(minutes=10))

    sent_message = create_message(now - timedelta(minutes=5))
    sent_message = sent_message.claim(sent_message.created_at)
    sent_message = sent_message.mark_sent(sent_message.created_at)

    repository.save(pending_message)
    repository.save(sent_message)

    assert (
        repository.get_latest_created_at("store@example.com") == sent_message.created_at
    )


def test_get_latest_created_at_returns_none_without_messages(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")

    assert repository.get_latest_created_at("store@example.com") is None


def test_repository_migrates_existing_table_with_claimed_at(tmp_path):
    import sqlite3

    database_path = tmp_path / "legacy_outbox.db"

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("""
            CREATE TABLE email_outbox (
                id TEXT PRIMARY KEY,
                recipient_email TEXT NOT NULL,
                encrypted_payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                next_attempt_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0
                    CHECK (attempts >= 0),
                status TEXT NOT NULL,
                sent_at TEXT,
                last_error_code TEXT
            )
        """)

    SQLiteEmailOutboxRepository(database_path)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(email_outbox)").fetchall()
        }

    assert "claimed_at" in columns

    # Повторная инициализация не должна повторно добавлять столбец.
    SQLiteEmailOutboxRepository(database_path)


def test_claim_due_rolls_back_without_unit_of_work(tmp_path, monkeypatch):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = create_message(now)
    repository.save(message)

    def raise_error(row):
        raise ValueError("Test rollback")

    monkeypatch.setattr(repository, "_to_message", raise_error)

    with pytest.raises(ValueError, match="Test rollback"):
        repository.claim_due(now, 10)

    monkeypatch.undo()

    assert repository.get_by_id(message.id) == message


@pytest.mark.parametrize("limit", [0, -1])
def test_claim_due_returns_empty_for_non_positive_limit(tmp_path, limit):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    repository.save(create_message())

    assert repository.claim_due(datetime.now(UTC), limit) == []


def test_claim_due_skips_message_when_domain_rejects_claim(tmp_path):
    from dataclasses import replace

    from domain.email_outbox_message import MAX_ATTEMPTS

    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = replace(create_message(now), attempts=MAX_ATTEMPTS)
    repository.save(message)

    assert repository.claim_due(now, 10) == []
    assert repository.get_by_id(message.id) == message


def test_claim_due_rejects_claim_without_timestamp(tmp_path, monkeypatch):
    from types import SimpleNamespace

    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    repository.save(create_message(now))

    message_without_timestamp = SimpleNamespace(
        claim=lambda _current_time: SimpleNamespace(claimed_at=None)
    )
    monkeypatch.setattr(
        repository,
        "_to_message",
        lambda row: message_without_timestamp,
    )

    with pytest.raises(
        RuntimeError,
        match="Claimed email message has no claim timestamp",
    ):
        repository.claim_due(now, 10)


def test_claim_due_skips_message_when_update_affects_no_rows(tmp_path):
    repository = SQLiteEmailOutboxRepository(tmp_path / "outbox.db")
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    message = create_message(now)
    repository.save(message)

    with repository._connection() as connection:
        connection.execute("""
            CREATE TRIGGER ignore_email_outbox_claim
            BEFORE UPDATE ON email_outbox
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)

    assert repository.claim_due(now, 10) == []
    assert repository.get_by_id(message.id) == message
