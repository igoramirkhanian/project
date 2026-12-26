from typing import Protocol
from uuid import UUID

from domain.credential_recovery_request import CredentialRecoveryRequest


class CredentialRecoveryRepository(Protocol):
    def save(self, request: CredentialRecoveryRequest) -> None: ...

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> CredentialRecoveryRequest | None: ...

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> CredentialRecoveryRequest | None: ...

    def update(self, request: CredentialRecoveryRequest) -> None: ...
