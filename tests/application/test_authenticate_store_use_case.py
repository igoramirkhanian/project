import hashlib
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from application.authenticate_store_use_case import AuthenticateStoreUseCase
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class FakeStoreRepository:
    def __init__(self, store: Store | None = None):
        self.store = store

    def save(self, store: Store) -> None:
        self.store = store

    def get_by_id(self, store_id):
        if self.store is not None and self.store.id == store_id:
            return self.store
        return None

    def get_by_email(self, email):
        if self.store is not None and self.store.email == email:
            return self.store
        return None

    def update(self, store: Store) -> None:
        self.store = store


class FakeCredentialRepository:
    def __init__(self, credential: StoreCredential | None = None):
        self.credential = credential

    def save(self, credential: StoreCredential) -> None:
        self.credential = credential

    def get_by_id(self, credential_id):
        if self.credential is not None and self.credential.id == credential_id:
            return self.credential
        return None

    def get_by_key_hash(self, key_hash):
        if self.credential is not None and self.credential.key_hash == key_hash:
            return self.credential
        return None

    def get_by_store_id(self, store_id):
        if self.credential is not None and self.credential.store_id == store_id:
            return [self.credential]
        return []

    def update(self, credential: StoreCredential) -> None:
        self.credential = credential


def create_use_case(store, credential):
    return AuthenticateStoreUseCase(
        FakeStoreRepository(store),
        FakeCredentialRepository(credential),
    )


def test_authenticate_active_store():
    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    secret_key = "test-secret-key"

    key_hash = hashlib.sha256(secret_key.encode()).hexdigest()
    credential = StoreCredential.create(store.id, key_hash)

    use_case = create_use_case(store, credential)

    assert use_case.execute(secret_key) == store.id


def test_authenticate_rejects_unknown_key():
    use_case = create_use_case(None, None)

    with pytest.raises(ValueError) as exc_info:
        use_case.execute("unknown-secret-key")

    assert str(exc_info.value) == "Invalid API key"


def test_authenticate_rejects_revoked_key():
    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    secret_key = "test-secret-key"

    key_hash = hashlib.sha256(secret_key.encode()).hexdigest()
    credential = StoreCredential(
        id=StoreCredential.create(store.id, key_hash).id,
        store_id=store.id,
        key_hash=key_hash,
        revoked_at=datetime.now(UTC),
    )

    use_case = create_use_case(store, credential)

    with pytest.raises(ValueError) as exc_info:
        use_case.execute(secret_key)

    assert str(exc_info.value) == "Invalid API key"


@pytest.mark.parametrize(
    "status",
    [StoreStatus.PENDING, StoreStatus.BLOCKED],
)
def test_authenticate_rejects_inactive_store(status):
    store = replace(Store.create(), status=status)
    secret_key = "test-secret-key"

    key_hash = hashlib.sha256(secret_key.encode()).hexdigest()
    credential = StoreCredential.create(store.id, key_hash)

    use_case = create_use_case(store, credential)

    with pytest.raises(ValueError) as exc_info:
        use_case.execute(secret_key)

    assert str(exc_info.value) == "Store is not active"
