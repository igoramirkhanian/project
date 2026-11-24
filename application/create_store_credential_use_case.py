import hashlib
import secrets
from uuid import UUID

from application.store_credential_creation_result import (
    StoreCredentialCreationResult,
)
from application.store_credential_repository import (
    StoreCredentialRepository,
)
from application.store_repository import StoreRepository
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class CreateStoreCredentialUseCase:
    def __init__(
        self,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
    ):
        self.store_repository = store_repository
        self.credential_repository = credential_repository

    def execute(self, store_id: UUID) -> StoreCredentialCreationResult:
        store = self.store_repository.get_by_id(store_id)

        if store is None:
            raise ValueError("Store not found")

        if store.status != StoreStatus.ACTIVE:
            raise ValueError("Store is not active")

        secret_key = secrets.token_urlsafe(32)
        key_hash = hashlib.sha256(secret_key.encode()).hexdigest()

        credential = StoreCredential.create(
            store_id=store_id,
            key_hash=key_hash,
        )

        self.credential_repository.save(credential)

        return StoreCredentialCreationResult(
            credential_id=credential.id,
            store_id=credential.store_id,
            secret_key=secret_key,
            created_at=credential.created_at,
        )
