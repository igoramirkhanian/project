from typing import Protocol
from uuid import UUID

from domain.credential_rotation_request import CredentialRotationRequest


class CredentialRotationRepository(Protocol):
    def save(self, request: CredentialRotationRequest) -> None: ...

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> CredentialRotationRequest | None: ...

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> CredentialRotationRequest | None: ...

    def update(self, request: CredentialRotationRequest) -> None: ...
