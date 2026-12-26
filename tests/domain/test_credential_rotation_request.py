from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.credential_rotation_request import CredentialRotationRequest
from domain.credential_rotation_status import CredentialRotationStatus


@pytest.fixture
def rotation_request():
    now = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    return CredentialRotationRequest.create(
        operation_id=uuid4(),
        store_id=uuid4(),
        new_key_hash="new-key-hash",
        challenge_hash="challenge-hash",
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )


def test_create_rotation_request(rotation_request):
    assert rotation_request.status == CredentialRotationStatus.PENDING
    assert rotation_request.failed_attempts == 0
    assert rotation_request.completed_at is None
    assert rotation_request.new_key_hash == "new-key-hash"


@pytest.mark.parametrize(
    ("new_key_hash", "challenge_hash", "expected_message"),
    [
        ("", "challenge-hash", "New key hash is required"),
        ("new-key-hash", "", "Challenge hash is required"),
    ],
)
def test_create_rejects_empty_hashes(
    new_key_hash,
    challenge_hash,
    expected_message,
):
    with pytest.raises(ValueError, match=f"^{expected_message}$"):
        CredentialRotationRequest.create(
            operation_id=uuid4(),
            store_id=uuid4(),
            new_key_hash=new_key_hash,
            challenge_hash=challenge_hash,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )


def test_failed_attempt_increments_counter(rotation_request):
    updated = rotation_request.record_failed_attempt(max_attempts=5)

    assert updated.failed_attempts == 1
    assert updated.status == CredentialRotationStatus.PENDING
    assert rotation_request.failed_attempts == 0


def test_last_failed_attempt_locks_request(rotation_request):
    updated = rotation_request

    for _ in range(5):
        updated = updated.record_failed_attempt(max_attempts=5)

    assert updated.failed_attempts == 5
    assert updated.status == CredentialRotationStatus.LOCKED


def test_failed_attempt_rejects_non_pending_request(rotation_request):
    locked = rotation_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(
        ValueError,
        match="^Rotation request is not pending$",
    ):
        locked.record_failed_attempt(max_attempts=5)


def test_mark_completed(rotation_request):
    completed_at = rotation_request.created_at + timedelta(minutes=5)

    updated = rotation_request.mark_completed(completed_at)

    assert updated.status == CredentialRotationStatus.COMPLETED
    assert updated.completed_at == completed_at
    assert rotation_request.status == CredentialRotationStatus.PENDING


def test_mark_completed_rejects_expired_request(rotation_request):
    with pytest.raises(ValueError, match="expired"):
        rotation_request.mark_completed(rotation_request.expires_at)


def test_mark_expired(rotation_request):
    updated = rotation_request.mark_expired(rotation_request.expires_at)

    assert updated.status == CredentialRotationStatus.EXPIRED
    assert rotation_request.status == CredentialRotationStatus.PENDING


def test_mark_expired_rejects_request_before_expiration(rotation_request):
    with pytest.raises(ValueError, match="has not expired"):
        rotation_request.mark_expired(
            rotation_request.expires_at - timedelta(seconds=1)
        )


def test_failed_attempt_rejects_non_positive_limit(rotation_request):
    with pytest.raises(ValueError, match="must be positive"):
        rotation_request.record_failed_attempt(max_attempts=0)


def test_mark_completed_rejects_non_pending_request(rotation_request):
    locked = rotation_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="not pending"):
        locked.mark_completed(rotation_request.created_at)


def test_mark_expired_rejects_non_pending_request(rotation_request):
    locked = rotation_request.record_failed_attempt(max_attempts=1)

    with pytest.raises(ValueError, match="not pending"):
        locked.mark_expired(rotation_request.expires_at)


def test_create_uses_utc_when_created_at_is_not_provided():
    request = CredentialRotationRequest.create(
        operation_id=uuid4(),
        store_id=uuid4(),
        new_key_hash="new-key-hash",
        challenge_hash="challenge-hash",
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )

    assert request.created_at.tzinfo is UTC
