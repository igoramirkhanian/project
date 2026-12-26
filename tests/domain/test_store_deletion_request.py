from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus


def create_request():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    return StoreDeletionRequest.create(
        operation_id=uuid4(),
        store_id=uuid4(),
        email=" Shop@Example.com ",
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_create_normalizes_email():
    request = create_request()

    assert request.email == "shop@example.com"


def test_create_rejects_empty_email():
    now = datetime.now(UTC)

    with pytest.raises(ValueError, match="Email is required"):
        StoreDeletionRequest.create(
            operation_id=uuid4(),
            store_id=uuid4(),
            email="  ",
            challenge_hash="challenge-hash",
            expires_at=now + timedelta(minutes=30),
        )


def test_create_rejects_empty_challenge_hash():
    now = datetime.now(UTC)

    with pytest.raises(ValueError, match="Challenge hash is required"):
        StoreDeletionRequest.create(
            operation_id=uuid4(),
            store_id=uuid4(),
            email="shop@example.com",
            challenge_hash="",
            expires_at=now + timedelta(minutes=30),
        )


def test_record_failed_attempt():
    request = create_request()

    updated = request.record_failed_attempt(max_attempts=5)

    assert updated.failed_attempts == 1
    assert updated.status == StoreDeletionStatus.PENDING
    assert request.failed_attempts == 0


def test_request_becomes_locked_at_maximum_attempts():
    request = create_request()

    for _ in range(4):
        request = request.record_failed_attempt(max_attempts=5)

    locked = request.record_failed_attempt(max_attempts=5)

    assert locked.failed_attempts == 5
    assert locked.status == StoreDeletionStatus.LOCKED


def test_record_failed_attempt_rejects_non_positive_limit():
    request = create_request()

    with pytest.raises(ValueError, match="Maximum attempts must be positive"):
        request.record_failed_attempt(max_attempts=0)


def test_mark_confirmed():
    request = create_request()
    confirmed_at = request.created_at + timedelta(minutes=5)

    confirmed = request.mark_confirmed(confirmed_at)

    assert confirmed.status == StoreDeletionStatus.CONFIRMED
    assert confirmed.confirmed_at == confirmed_at
    assert request.status == StoreDeletionStatus.PENDING


def test_mark_confirmed_rejects_expired_request():
    request = create_request()

    with pytest.raises(ValueError, match="Deletion request has expired"):
        request.mark_confirmed(request.expires_at)


def test_mark_expired():
    request = create_request()

    expired = request.mark_expired(request.expires_at)

    assert expired.status == StoreDeletionStatus.EXPIRED


def test_mark_expired_rejects_request_before_expiration():
    request = create_request()

    with pytest.raises(ValueError, match="Deletion request has not expired"):
        request.mark_expired(request.expires_at - timedelta(seconds=1))


def test_confirmed_request_cannot_record_failed_attempt():
    request = create_request()
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))

    with pytest.raises(ValueError, match="Deletion request is not pending"):
        confirmed.record_failed_attempt(max_attempts=5)


def test_mark_completed():
    request = create_request()
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))

    completed = confirmed.mark_completed()

    assert completed.status == StoreDeletionStatus.COMPLETED
    assert confirmed.status == StoreDeletionStatus.CONFIRMED


def test_mark_completed_rejects_pending_request():
    request = create_request()

    with pytest.raises(ValueError, match="Deletion request is not confirmed"):
        request.mark_completed()


def test_mark_completed_rejects_repeated_completion():
    request = create_request()
    confirmed = request.mark_confirmed(request.created_at + timedelta(minutes=5))
    completed = confirmed.mark_completed()

    with pytest.raises(ValueError, match="Deletion request is not confirmed"):
        completed.mark_completed()


def test_mark_confirmed_rejects_non_pending_request():
    request = create_request()
    locked = request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="Deletion request is not pending"):
        locked.mark_confirmed(request.created_at)


def test_mark_expired_rejects_non_pending_request():
    request = create_request()
    locked = request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="Deletion request is not pending"):
        locked.mark_expired(request.expires_at)
