import hashlib
from uuid import UUID

from application.store_credential_repository import (
    StoreCredentialRepository,
)
from application.store_repository import StoreRepository
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class AuthenticateStoreUseCase:
    def __init__(
        self,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
    ):
        self.store_repository = store_repository
        self.credential_repository = credential_repository

    def _authenticate(
        self,
        secret_key: str,
    ) -> tuple[Store, StoreCredential]:
        key_hash = hashlib.sha256(secret_key.encode()).hexdigest()

        credential = self.credential_repository.get_by_key_hash(key_hash)

        if credential is None or not credential.is_active:
            raise ValueError("Invalid API key")

        store = self.store_repository.get_by_id(credential.store_id)

        if store is None or store.status != StoreStatus.ACTIVE:
            raise ValueError("Store is not active")

        return store, credential

    def execute(self, secret_key: str) -> UUID:
        store, _ = self._authenticate(secret_key)
        return store.id

    def execute_with_credential(
        self,
        secret_key: str,
    ) -> tuple[UUID, UUID]:
        store, credential = self._authenticate(secret_key)
        return store.id, credential.id
