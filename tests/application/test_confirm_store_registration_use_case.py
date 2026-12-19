import hashlib
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from application.confirm_store_registration_use_case import (
    ConfirmStoreRegistrationUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from domain.registration_status import RegistrationStatus
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest
from domain.store_status import StoreStatus


class FakeRegistrationRepository:
    def __init__(self, request=None):
        self.request = request

    def save(self, request):
        self.request = request

    def get_by_id(self, request_id):
        if self.request is not None and self.request.id == request_id:
            return self.request
        return None

    def get_pending_by_email(self, email):
        if (
            self.request is not None
            and self.request.email == email
            and self.request.status == RegistrationStatus.PENDING
        ):
            return self.request
        return None

    def get_by_token_hash(self, token_hash):
        if self.request is not None and self.request.token_hash == token_hash:
            return self.request
        return None

    def update(self, request):
        self.request = request


class FakeStoreRepository:
    def __init__(self):
        self.stores = []

    def save(self, store):
        self.stores.append(store)

    def get_by_id(self, store_id):
        return next(
            (store for store in self.stores if store.id == store_id),
            None,
        )

    def get_by_email(self, email):
        return next(
            (store for store in self.stores if store.email == email),
            None,
        )

    def update(self, store):
        for index, existing in enumerate(self.stores):
            if existing.id == store.id:
                self.stores[index] = store
                return


class FakeCredentialRepository:
    def __init__(self):
        self.credentials = []

    def save(self, credential):
        self.credentials.append(credential)

    def get_by_id(self, credential_id):
        return next(
            (item for item in self.credentials if item.id == credential_id),
            None,
        )

    def get_by_key_hash(self, key_hash):
        return next(
            (item for item in self.credentials if item.key_hash == key_hash),
            None,
        )

    def get_by_store_id(self, store_id):
        return [item for item in self.credentials if item.store_id == store_id]

    def update(self, credential):
        for index, existing in enumerate(self.credentials):
            if existing.id == credential.id:
                self.credentials[index] = credential
                return


class FakeUnitOfWork:
    def __init__(self):
        self.transaction_count = 0
        self.transaction_active = False

    @property
    def connection(self):
        return None

    @contextmanager
    def transaction(self):
        self.transaction_count += 1
        self.transaction_active = True
        try:
            yield None
        finally:
            self.transaction_active = False


def create_use_case(
    *,
    request=None,
    now=None,
    store_repository=None,
):
    now = now or datetime(2026, 12, 19, 10, 0, tzinfo=UTC)

    registration_repository = FakeRegistrationRepository(request)
    store_repository = store_repository or FakeStoreRepository()
    credential_repository = FakeCredentialRepository()
    unit_of_work = FakeUnitOfWork()

    credential_use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    use_case = ConfirmStoreRegistrationUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        credential_use_case=credential_use_case,
        unit_of_work=unit_of_work,
        clock=lambda: now,
    )

    return (
        use_case,
        registration_repository,
        store_repository,
        credential_repository,
        unit_of_work,
        now,
    )


def create_request(
    *,
    token="confirmation-token",
    now=None,
    **overrides,
):
    now = now or datetime(2026, 12, 19, 10, 0, tzinfo=UTC)

    request = StoreRegistrationRequest.create(
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        token_expires_at=now + timedelta(minutes=30),
        expires_at=now + timedelta(hours=24),
    )

    return replace(request, **overrides)


def test_confirms_registration_creates_active_store_and_credential(
    monkeypatch,
):
    token = "confirmation-token"
    request = create_request(token=token)

    (
        use_case,
        registration_repository,
        store_repository,
        credential_repository,
        unit_of_work,
        now,
    ) = create_use_case(request=request)

    monkeypatch.setattr(
        "application.create_store_credential_use_case.secrets.token_urlsafe",
        lambda _length: "store-secret-key",
    )

    result = use_case.execute(token)

    assert result.request.status == RegistrationStatus.VERIFIED
    assert result.request.verified_at == now
    assert result.request.store_id == result.store.id

    assert result.store.name == "Example Store"
    assert result.store.email == "store@example.com"
    assert result.store.phone == "+123456789"
    assert result.store.status == StoreStatus.ACTIVE
    assert store_repository.stores == [result.store]

    assert result.credential.store_id == result.store.id
    assert result.credential.secret_key == "store-secret-key"
    assert len(credential_repository.credentials) == 1

    saved_credential = credential_repository.credentials[0]
    assert saved_credential.key_hash == hashlib.sha256(b"store-secret-key").hexdigest()
    assert saved_credential.key_hash != result.credential.secret_key

    assert registration_repository.request == result.request
    assert unit_of_work.transaction_count == 1
    assert unit_of_work.transaction_active is False


@pytest.mark.parametrize(
    "token",
    ["", "   ", "wrong-token"],
)
def test_rejects_invalid_confirmation_token(token):
    request = create_request()
    (
        use_case,
        _,
        store_repository,
        credential_repository,
        unit_of_work,
        _,
    ) = create_use_case(request=request)

    expected_message = (
        "Invalid confirmation token"
        if not token or not token.strip()
        else "Invalid or expired confirmation token"
    )

    with pytest.raises(ValueError, match=expected_message):
        use_case.execute(token)

    assert store_repository.stores == []
    assert credential_repository.credentials == []
    expected_transactions = 0 if not token or not token.strip() else 1
    assert unit_of_work.transaction_count == expected_transactions


def test_rejects_expired_confirmation_token():
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    request = create_request(
        now=now,
        token_expires_at=now - timedelta(seconds=1),
    )
    (
        use_case,
        _,
        store_repository,
        credential_repository,
        unit_of_work,
        _,
    ) = create_use_case(request=request, now=now)

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation token",
    ):
        use_case.execute("confirmation-token")

    assert store_repository.stores == []
    assert credential_repository.credentials == []
    assert unit_of_work.transaction_count == 1


def test_rejects_already_verified_request():
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    request = create_request(
        now=now,
        status=RegistrationStatus.VERIFIED,
        verified_at=now,
    )
    (
        use_case,
        _,
        store_repository,
        credential_repository,
        _,
        _,
    ) = create_use_case(request=request, now=now)

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation token",
    ):
        use_case.execute("confirmation-token")

    assert store_repository.stores == []
    assert credential_repository.credentials == []


def test_rejects_email_already_registered():
    request = create_request()
    existing_store = Store.create(
        name="Existing Store",
        email="store@example.com",
    )
    store_repository = FakeStoreRepository()
    store_repository.save(existing_store)

    (
        use_case,
        _,
        _,
        credential_repository,
        _,
        _,
    ) = create_use_case(
        request=request,
        store_repository=store_repository,
    )

    with pytest.raises(
        ValueError,
        match="Store with this email already exists",
    ):
        use_case.execute("confirmation-token")

    assert store_repository.stores == [existing_store]
    assert credential_repository.credentials == []


def test_rejects_request_with_too_many_failed_attempts():
    request = create_request(failed_attempts=10)
    (
        use_case,
        _,
        store_repository,
        credential_repository,
        _,
        _,
    ) = create_use_case(request=request)

    with pytest.raises(
        ValueError,
        match="Invalid or expired confirmation token",
    ):
        use_case.execute("confirmation-token")

    assert store_repository.stores == []
    assert credential_repository.credentials == []
