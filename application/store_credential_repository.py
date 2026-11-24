from typing import Protocol
from uuid import UUID

from domain.store_credential import StoreCredential


class StoreCredentialRepository(Protocol):
    def save(self, credential: StoreCredential) -> None: ...

    def get_by_id(
        self,
        credential_id: UUID,
    ) -> StoreCredential | None: ...

    def get_by_key_hash(
        self,
        key_hash: str,
    ) -> StoreCredential | None: ...

    def get_by_store_id(
        self,
        store_id: UUID,
    ) -> list[StoreCredential]: ...

    def update(self, credential: StoreCredential) -> None: ...
