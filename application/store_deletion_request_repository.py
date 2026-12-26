from typing import Protocol
from uuid import UUID

from domain.store_deletion_request import StoreDeletionRequest


class StoreDeletionRequestRepository(Protocol):
    def save(self, request: StoreDeletionRequest) -> None: ...

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> StoreDeletionRequest | None: ...

    def get_pending_by_store_id(
        self,
        store_id: UUID,
    ) -> StoreDeletionRequest | None: ...

    def get_confirmed_by_store_id(
        self,
        store_id: UUID,
    ) -> StoreDeletionRequest | None: ...

    def get_pending_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None: ...

    def get_confirmed_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None: ...

    def get_completed_by_email(
        self,
        email: str,
    ) -> StoreDeletionRequest | None: ...

    def update(self, request: StoreDeletionRequest) -> None: ...
