from dataclasses import replace

import pytest

from application.authenticate_store_use_case import (
    AuthenticateStoreUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from application.revoke_store_credential_use_case import (
    RevokeStoreCredentialUseCase,
)
from domain.store import Store
from domain.store_status import StoreStatus
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def create_repositories(database_path):
    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)
    return store_repository, credential_repository


def test_authenticate_with_sqlite_repositories(tmp_path):
    database_path = tmp_path / "authentication.db"
    stores, credentials = create_repositories(database_path)

    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    stores.save(store)

    creation = CreateStoreCredentialUseCase(stores, credentials)
    result = creation.execute(store.id)

    authentication = AuthenticateStoreUseCase(stores, credentials)

    assert authentication.execute(result.secret_key) == store.id


def test_authenticate_rejects_revoked_key_with_sqlite_repositories(
    tmp_path,
):
    database_path = tmp_path / "authentication.db"
    stores, credentials = create_repositories(database_path)

    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    stores.save(store)

    creation = CreateStoreCredentialUseCase(stores, credentials)
    result = creation.execute(store.id)

    revoke = RevokeStoreCredentialUseCase(credentials)
    revoke.execute(store.id, result.credential_id)

    authentication = AuthenticateStoreUseCase(stores, credentials)

    with pytest.raises(ValueError, match="Invalid API key"):
        authentication.execute(result.secret_key)
