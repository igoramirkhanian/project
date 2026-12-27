import hashlib
from dataclasses import replace
from uuid import UUID

import pytest

from application.authenticate_store_use_case import (
    AuthenticateStoreUseCase,
)
from application.login_store_use_case import LoginStoreUseCase
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class FakeStoreRepository:
    def __init__(self, stores: list[Store]) -> None:
        self.stores = stores

    def save(self, store: Store) -> None:
        self.stores.append(store)

    def get_by_id(self, store_id: UUID) -> Store | None:
        return next(
            (store for store in self.stores if store.id == store_id),
            None,
        )

    def get_by_email(self, email: str) -> Store | None:
        return next(
            (store for store in self.stores if store.email == email),
            None,
        )

    def update(self, store: Store) -> None:
        self.stores = [
            store if existing.id == store.id else existing for existing in self.stores
        ]


class FakeCredentialRepository:
    def __init__(
        self,
        credentials: list[StoreCredential],
    ) -> None:
        self.credentials = credentials

    def save(self, credential: StoreCredential) -> None:
        self.credentials.append(credential)

    def get_by_id(
        self,
        credential_id: UUID,
    ) -> StoreCredential | None:
        return next(
            (
                credential
                for credential in self.credentials
                if credential.id == credential_id
            ),
            None,
        )

    def get_by_key_hash(self, key_hash: str) -> StoreCredential | None:
        return next(
            (
                credential
                for credential in self.credentials
                if credential.key_hash == key_hash
            ),
            None,
        )

    def get_by_store_id(
        self,
        store_id: UUID,
    ) -> list[StoreCredential]:
        return [
            credential
            for credential in self.credentials
            if credential.store_id == store_id
        ]

    def update(self, credential: StoreCredential) -> None:
        self.credentials = [
            credential if existing.id == credential.id else existing
            for existing in self.credentials
        ]


def create_login_use_case(
    stores: list[Store],
    credentials: list[StoreCredential],
) -> LoginStoreUseCase:
    store_repository = FakeStoreRepository(stores)
    credential_repository = FakeCredentialRepository(credentials)

    authenticate_use_case = AuthenticateStoreUseCase(
        store_repository,
        credential_repository,
    )

    return LoginStoreUseCase(
        store_repository,
        authenticate_use_case,
    )


def create_credential(store: Store, api_key: str) -> StoreCredential:
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    return StoreCredential.create(store.id, key_hash)


def test_login_succeeds_with_correct_email_and_api_key():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.ACTIVE,
    )
    api_key = "test-secret-key"
    credential = create_credential(store, api_key)

    use_case = create_login_use_case([store], [credential])

    assert use_case.execute("store@example.com", api_key) == store.id


def test_login_normalizes_email():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.ACTIVE,
    )
    api_key = "test-secret-key"
    credential = create_credential(store, api_key)

    use_case = create_login_use_case([store], [credential])

    assert use_case.execute("  STORE@EXAMPLE.COM  ", api_key) == store.id


def test_login_rejects_unknown_email():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.ACTIVE,
    )
    api_key = "test-secret-key"
    credential = create_credential(store, api_key)

    use_case = create_login_use_case([store], [credential])

    with pytest.raises(ValueError, match="Invalid email or API key"):
        use_case.execute("unknown@example.com", api_key)


def test_login_rejects_api_key_of_another_store():
    first_store = replace(
        Store.create(email="first@example.com"),
        status=StoreStatus.ACTIVE,
    )
    second_store = replace(
        Store.create(email="second@example.com"),
        status=StoreStatus.ACTIVE,
    )
    api_key = "second-store-secret-key"
    credential = create_credential(second_store, api_key)

    use_case = create_login_use_case(
        [first_store, second_store],
        [credential],
    )

    with pytest.raises(ValueError, match="Invalid email or API key"):
        use_case.execute("first@example.com", api_key)


def test_login_rejects_unknown_api_key():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.ACTIVE,
    )

    use_case = create_login_use_case([store], [])

    with pytest.raises(ValueError, match="Invalid API key"):
        use_case.execute("store@example.com", "unknown-secret-key")


def test_login_rejects_inactive_store():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.BLOCKED,
    )
    api_key = "test-secret-key"
    credential = create_credential(store, api_key)

    use_case = create_login_use_case([store], [credential])

    with pytest.raises(ValueError, match="Store is not active"):
        use_case.execute("store@example.com", api_key)


def test_login_rejects_empty_email():
    use_case = create_login_use_case([], [])

    with pytest.raises(ValueError, match="Invalid email or API key"):
        use_case.execute("   ", "test-secret-key")


def test_login_rejects_empty_api_key():
    use_case = create_login_use_case([], [])

    with pytest.raises(ValueError, match="Invalid email or API key"):
        use_case.execute("store@example.com", "")


def test_login_returns_store_id_and_credential_id():
    store = replace(
        Store.create(email="store@example.com"),
        status=StoreStatus.ACTIVE,
    )
    api_key = "test-secret-key"
    credential = create_credential(store, api_key)

    use_case = create_login_use_case([store], [credential])

    assert use_case.execute_with_credential(
        "store@example.com",
        api_key,
    ) == (store.id, credential.id)
