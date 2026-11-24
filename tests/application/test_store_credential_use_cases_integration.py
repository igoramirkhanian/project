import hashlib
from dataclasses import replace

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


def test_create_credential_with_sqlite_repositories(tmp_path):
    database_path = tmp_path / "integration.db"
    store_repository, credential_repository = create_repositories(database_path)

    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    store_repository.save(store)

    use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )

    result = use_case.execute(store.id)

    key_hash = hashlib.sha256(result.secret_key.encode()).hexdigest()

    saved_credential = credential_repository.get_by_key_hash(key_hash)

    assert saved_credential is not None
    assert saved_credential.id == result.credential_id
    assert saved_credential.store_id == store.id
    assert saved_credential.key_hash == key_hash
    assert saved_credential.key_hash != result.secret_key


def test_revoke_credential_with_sqlite_repositories(tmp_path):
    database_path = tmp_path / "integration.db"
    store_repository, credential_repository = create_repositories(database_path)

    store = replace(Store.create(), status=StoreStatus.ACTIVE)
    store_repository.save(store)

    create_use_case = CreateStoreCredentialUseCase(
        store_repository,
        credential_repository,
    )
    creation_result = create_use_case.execute(store.id)

    revoke_use_case = RevokeStoreCredentialUseCase(credential_repository)
    revoke_use_case.execute(
        store.id,
        creation_result.credential_id,
    )

    revoked_credential = credential_repository.get_by_id(creation_result.credential_id)

    assert revoked_credential is not None
    assert revoked_credential.revoked_at is not None
    assert revoked_credential.is_active is False
