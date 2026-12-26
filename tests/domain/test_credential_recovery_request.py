from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.credential_recovery_request import CredentialRecoveryRequest
from domain.credential_recovery_status import CredentialRecoveryStatus


@pytest.fixture
def recovery_request():
    now = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    return CredentialRecoveryRequest.create(
        operation_id=uuid4(),
        store_id=uuid4(),
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_create_recovery_request(recovery_request):
    assert recovery_request.status == CredentialRecoveryStatus.PENDING
    assert recovery_request.failed_attempts == 0
    assert recovery_request.completed_at is None
    assert recovery_request.challenge_hash == "challenge-hash"
    assert not hasattr(recovery_request, "new_key_hash")


def test_create_rejects_empty_challenge_hash():
    with pytest.raises(ValueError, match="Challenge hash is required"):
        CredentialRecoveryRequest.create(
            operation_id=uuid4(),
            store_id=uuid4(),
            challenge_hash="",
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )


def test_failed_attempt_increments_counter(recovery_request):
    updated = recovery_request.record_failed_attempt(max_attempts=5)

    assert updated.failed_attempts == 1
    assert updated.status == CredentialRecoveryStatus.PENDING
    assert recovery_request.failed_attempts == 0


def test_last_failed_attempt_locks_request(recovery_request):
    updated = recovery_request

    for _ in range(5):
        updated = updated.record_failed_attempt(max_attempts=5)

    assert updated.failed_attempts == 5
    assert updated.status == CredentialRecoveryStatus.LOCKED


def test_failed_attempt_rejects_non_pending_request(recovery_request):
    locked = recovery_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="not pending"):
        locked.record_failed_attempt(max_attempts=5)


def test_failed_attempt_rejects_non_positive_limit(recovery_request):
    with pytest.raises(ValueError, match="must be positive"):
        recovery_request.record_failed_attempt(max_attempts=0)


def test_mark_completed(recovery_request):
    completed_at = recovery_request.created_at + timedelta(minutes=5)

    updated = recovery_request.mark_completed(completed_at)

    assert updated.status == CredentialRecoveryStatus.COMPLETED
    assert updated.completed_at == completed_at
    assert recovery_request.status == CredentialRecoveryStatus.PENDING


def test_mark_completed_rejects_expired_request(recovery_request):
    with pytest.raises(ValueError, match="expired"):
        recovery_request.mark_completed(recovery_request.expires_at)


def test_mark_expired(recovery_request):
    updated = recovery_request.mark_expired(recovery_request.expires_at)

    assert updated.status == CredentialRecoveryStatus.EXPIRED
    assert recovery_request.status == CredentialRecoveryStatus.PENDING


def test_mark_expired_rejects_request_before_expiration(recovery_request):
    with pytest.raises(ValueError, match="has not expired"):
        recovery_request.mark_expired(
            recovery_request.expires_at - timedelta(seconds=1)
        )


def test_mark_completed_rejects_non_pending_request(recovery_request):
    locked = recovery_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="not pending"):
        locked.mark_completed(recovery_request.created_at)


def test_mark_expired_rejects_non_pending_request(recovery_request):
    locked = recovery_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="not pending"):
        locked.mark_expired(recovery_request.expires_at)
