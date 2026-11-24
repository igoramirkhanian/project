import hashlib

from application.store_credential_repository import (
    StoreCredentialRepository,
)
from application.store_repository import StoreRepository
from domain.store_status import StoreStatus


class AuthenticateStoreUseCase:
    def __init__(
        self,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
    ):
        self.store_repository = store_repository
        self.credential_repository = credential_repository

    def execute(self, secret_key: str):
        key_hash = hashlib.sha256(secret_key.encode()).hexdigest()

        credential = self.credential_repository.get_by_key_hash(key_hash)

        if credential is None or not credential.is_active:
            raise ValueError("Invalid API key")

        store = self.store_repository.get_by_id(credential.store_id)

        if store is None or store.status != StoreStatus.ACTIVE:
            raise ValueError("Store is not active")

        return store.id
