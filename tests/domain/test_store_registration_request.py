from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from domain.registration_status import RegistrationStatus
from domain.store_registration_request import StoreRegistrationRequest


def create_request() -> StoreRegistrationRequest:
    now = datetime.now(UTC)

    return StoreRegistrationRequest.create(
        name="Example Store",
        email="store@example.com",
        phone="+31612345678",
        token_hash="hashed-token",
        token_expires_at=now + timedelta(minutes=30),
        expires_at=now + timedelta(hours=24),
    )


def test_registration_request_has_unique_id():
    request = create_request()

    assert isinstance(request.id, UUID)


def test_each_request_gets_unique_id():
    request_1 = create_request()
    request_2 = create_request()

    assert request_1.id != request_2.id


def test_registration_request_stores_contact_data():
    request = create_request()

    assert request.name == "Example Store"
    assert request.email == "store@example.com"
    assert request.phone == "+31612345678"


def test_registration_request_stores_token_hash():
    request = create_request()

    assert request.token_hash == "hashed-token"


def test_new_registration_request_has_pending_status():
    request = create_request()

    assert request.status == RegistrationStatus.PENDING


def test_registration_request_has_zero_failed_attempts():
    request = create_request()

    assert request.failed_attempts == 0


def test_registration_request_has_utc_creation_time():
    request = create_request()

    assert request.created_at.tzinfo == UTC


def test_registration_request_is_immutable():
    request = create_request()

    with pytest.raises(FrozenInstanceError):
        setattr(request, "name", "Another Store")  # noqa: B010


def test_request_can_be_confirmed_before_expiration():
    request = create_request()

    assert request.can_be_confirmed(datetime.now(UTC))


def test_request_cannot_be_confirmed_after_token_expiration():
    request = create_request()
    now = request.token_expires_at + timedelta(seconds=1)

    assert not request.can_be_confirmed(now)


def test_request_cannot_be_confirmed_at_token_expiration():
    request = create_request()

    assert not request.can_be_confirmed(request.token_expires_at)


def test_request_cannot_be_confirmed_after_request_expiration():
    request = create_request()
    now = request.expires_at + timedelta(seconds=1)

    assert not request.can_be_confirmed(now)


def test_request_cannot_be_confirmed_at_request_expiration():
    request = create_request()

    assert not request.can_be_confirmed(request.expires_at)


def test_request_cannot_be_confirmed_when_request_expires_before_token():
    request = StoreRegistrationRequest(
        **{
            **create_request().__dict__,
            "token_expires_at": create_request().expires_at + timedelta(hours=1),
        }
    )

    assert not request.can_be_confirmed(request.expires_at)


def test_verified_request_cannot_be_confirmed_again():
    request = create_request()
    verified_request = StoreRegistrationRequest(
        **{
            **request.__dict__,
            "status": RegistrationStatus.VERIFIED,
        }
    )

    assert not verified_request.can_be_confirmed(datetime.now(UTC))


def test_request_cannot_be_confirmed_after_max_failed_attempts():
    request = create_request()
    locked_request = StoreRegistrationRequest(
        **{
            **request.__dict__,
            "failed_attempts": 10,
        }
    )

    assert not locked_request.can_be_confirmed(datetime.now(UTC))


def test_register_failed_attempt_increments_counter():
    request = create_request()

    updated_request = request.register_failed_attempt()

    assert updated_request.failed_attempts == 1
    assert request.failed_attempts == 0


def test_register_failed_attempt_does_not_exceed_limit():
    request = StoreRegistrationRequest(
        **{
            **create_request().__dict__,
            "failed_attempts": 10,
        }
    )

    updated_request = request.register_failed_attempt()

    assert updated_request.failed_attempts == 10


def test_mark_expired_after_request_expiration():
    request = create_request()
    now = request.expires_at + timedelta(seconds=1)

    updated_request = request.mark_expired(now)

    assert updated_request.status == RegistrationStatus.EXPIRED
    assert request.status == RegistrationStatus.PENDING


def test_mark_expired_before_request_expiration():
    request = create_request()
    now = request.expires_at - timedelta(seconds=1)

    updated_request = request.mark_expired(now)

    assert updated_request is request


def test_mark_expired_at_request_expiration():
    request = create_request()

    updated_request = request.mark_expired(request.expires_at)

    assert updated_request.status == RegistrationStatus.EXPIRED
    assert request.status == RegistrationStatus.PENDING


def test_mark_verified_sets_confirmation_data():
    request = create_request()
    store_id = UUID("12345678-1234-5678-1234-567812345678")
    now = datetime.now(UTC)

    updated_request = request.mark_verified(store_id, now)

    assert updated_request.status == RegistrationStatus.VERIFIED
    assert updated_request.store_id == store_id
    assert updated_request.verified_at == now
    assert request.status == RegistrationStatus.PENDING


def test_expired_token_cannot_verify_request():
    request = create_request()
    now = request.token_expires_at + timedelta(seconds=1)
    store_id = UUID("12345678-1234-5678-1234-567812345678")

    updated_request = request.mark_verified(store_id, now)

    assert updated_request is request
    assert updated_request.status == RegistrationStatus.PENDING


def test_verified_request_cannot_be_verified_again():
    request = create_request()
    store_id = UUID("12345678-1234-5678-1234-567812345678")
    now = datetime.now(UTC)

    verified_request = request.mark_verified(store_id, now)
    updated_request = verified_request.mark_verified(
        UUID("87654321-4321-8765-4321-876543218765"),
        now,
    )

    assert updated_request is verified_request
    assert updated_request.store_id == store_id


def test_replace_confirmation_token_updates_hash_and_expiration():
    request = create_request()
    now = datetime.now(UTC)
    new_hash = "new-hashed-token"
    new_expiration = now + timedelta(minutes=30)

    updated_request = request.replace_confirmation_token(
        token_hash=new_hash,
        token_expires_at=new_expiration,
        now=now,
    )

    assert updated_request.token_hash == new_hash
    assert updated_request.token_expires_at == new_expiration
    assert updated_request.expires_at == request.expires_at
    assert request.token_hash == "hashed-token"


def test_replace_confirmation_token_preserves_failed_attempts():
    request = StoreRegistrationRequest(
        **{
            **create_request().__dict__,
            "failed_attempts": 3,
        }
    )
    now = datetime.now(UTC)

    updated_request = request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request.failed_attempts == 3


def test_replace_confirmation_token_does_not_change_expired_request():
    request = create_request()
    now = request.expires_at + timedelta(seconds=1)

    updated_request = request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request is request


def test_replace_confirmation_token_does_not_change_request_at_expiration():
    request = create_request()
    now = request.expires_at

    updated_request = request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request is request
    assert updated_request.token_hash == "hashed-token"


def test_replace_confirmation_token_does_not_change_verified_request():
    request = create_request()
    now = datetime.now(UTC)
    store_id = UUID("12345678-1234-5678-1234-567812345678")

    verified_request = request.mark_verified(store_id, now)

    updated_request = verified_request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request is verified_request


def test_replace_confirmation_token_does_not_change_request_after_max_failed_attempts():
    request = StoreRegistrationRequest(
        **{
            **create_request().__dict__,
            "failed_attempts": 10,
        }
    )
    now = datetime.now(UTC)

    updated_request = request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request is request
    assert updated_request.token_hash == "hashed-token"


def test_replace_confirmation_token_does_not_change_expired_status_request():
    request = StoreRegistrationRequest(
        **{
            **create_request().__dict__,
            "status": RegistrationStatus.EXPIRED,
        }
    )
    now = datetime.now(UTC)

    updated_request = request.replace_confirmation_token(
        token_hash="new-hash",
        token_expires_at=now + timedelta(minutes=30),
        now=now,
    )

    assert updated_request is request
    assert updated_request.status == RegistrationStatus.EXPIRED
    assert updated_request.token_hash == "hashed-token"
