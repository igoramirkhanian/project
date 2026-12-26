from application.store_deletion_request_repository import (
    StoreDeletionRequestRepository,
)
from application.store_repository import StoreRepository
from domain.store_deletion_request import StoreDeletionRequest


class GetStoreDeletionRequestUseCase:
    def __init__(
        self,
        deletion_request_repository: StoreDeletionRequestRepository,
        store_repository: StoreRepository,
    ) -> None:
        self.deletion_request_repository = deletion_request_repository
        self.store_repository = store_repository

    def execute(self, email: str) -> StoreDeletionRequest | None:
        normalized_email = email.strip().lower()

        if not normalized_email:
            return None

        store = self.store_repository.get_by_email(normalized_email)

        if store is not None:
            pending = self.deletion_request_repository.get_pending_by_store_id(store.id)
            if pending is not None:
                return pending

            return self.deletion_request_repository.get_confirmed_by_store_id(store.id)

        confirmed = self.deletion_request_repository.get_confirmed_by_email(
            normalized_email
        )
        if confirmed is not None:
            return confirmed

        pending = self.deletion_request_repository.get_pending_by_email(
            normalized_email
        )
        if pending is not None:
            return pending

        return self.deletion_request_repository.get_completed_by_email(normalized_email)
