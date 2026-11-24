from dataclasses import replace
from pathlib import Path
from uuid import UUID

from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from domain.store import Store
from domain.store_status import StoreStatus
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def create_active_store_with_api_key(
    database_path: str | Path,
) -> tuple[UUID, str]:
    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)

    store = replace(
        Store.create(
            name="Test Store",
            email=None,
            phone=None,
        ),
        status=StoreStatus.ACTIVE,
    )

    store_repository.save(store)

    use_case = CreateStoreCredentialUseCase(
        store_repository=store_repository,
        credential_repository=credential_repository,
    )

    result = use_case.execute(store.id)

    return store.id, result.secret_key
