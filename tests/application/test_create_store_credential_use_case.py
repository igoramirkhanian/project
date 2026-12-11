import hashlib
from dataclasses import replace
from uuid import UUID

import pytest

from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class FakeStoreRepository:
    def __init__(self, store: Store | None = None):
        self.store = store

    def save(self, store: Store) -> None:
        self.store = store

    def get_by_id(self, store_id: UUID) -> Store | None:
        if self.store is not None and self.store.id == store_id:
            return self.store
        return None

    def get_by_email(self, email: str) -> Store | None:
        if self.store is not None and self.store.email == email:
            return self.store
        return None

    def update(self, store: Store) -> None:
        self.store = store


class FakeCredentialRepository:
    def __init__(self):
        self.credentials: list[StoreCredential] = []

    def save(self, credential: StoreCredential) -> None:
        self.credentials.append(credential)

    def get_by_id(self, credential_id: UUID) -> StoreCredential | None:
        return next(
            (item for item in self.credentials if item.id == credential_id),
            None,
        )

    def get_by_key_hash(self, key_hash: str) -> StoreCredential | None:
        return next(
            (item for item in self.credentials if item.key_hash == key_hash),
            None,
        )

    def get_by_store_id(self, store_id: UUID) -> list[StoreCredential]:
        return [item for item in self.credentials if item.store_id == store_id]

    def update(self, credential: StoreCredential) -> None:
        for index, item in enumerate(self.credentials):
            if item.id == credential.id:
                self.credentials[index] = credential
                return


def test_create_credential_for_active_store(monkeypatch):
    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    store_repository = FakeStoreRepository(store)
    credential_repository = FakeCredentialRepository()

    monkeypatch.setattr(
        "application.create_store_credential_use_case.secrets.token_urlsafe",
        lambda _length: "test-secret-key",
    )

    use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    result = use_case.execute(store.id)

    assert result.store_id == store.id
    assert isinstance(result.credential_id, UUID)
    assert result.secret_key == "test-secret-key"
    assert len(credential_repository.credentials) == 1

    saved = credential_repository.credentials[0]
    expected_hash = hashlib.sha256(b"test-secret-key").hexdigest()

    assert saved.key_hash == expected_hash
    assert saved.key_hash != result.secret_key
    assert saved.store_id == store.id


@pytest.mark.parametrize(
    "status",
    [StoreStatus.PENDING, StoreStatus.BLOCKED],
)
def test_create_credential_rejects_inactive_store(status):
    store = replace(Store.create(), status=status)
    store_repository = FakeStoreRepository(store)
    credential_repository = FakeCredentialRepository()

    use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    with pytest.raises(ValueError, match="Store is not active"):
        use_case.execute(store.id)

    assert credential_repository.credentials == []


def test_create_credential_rejects_unknown_store():
    store_repository = FakeStoreRepository()
    credential_repository = FakeCredentialRepository()

    use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    with pytest.raises(ValueError, match="Store not found"):
        use_case.execute(UUID("00000000-0000-0000-0000-000000000001"))

    assert credential_repository.credentials == []


def test_create_credential_generates_32_byte_urlsafe_secret(monkeypatch):
    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    generated_lengths = []

    def fake_token_urlsafe(length):
        generated_lengths.append(length)
        return "test-secret-key"

    monkeypatch.setattr(
        "application.create_store_credential_use_case.secrets.token_urlsafe",
        fake_token_urlsafe,
    )

    use_case = CreateStoreCredentialUseCase(
        FakeStoreRepository(store),
        FakeCredentialRepository(),
    )

    use_case.execute(store.id)

    assert generated_lengths == [32]
