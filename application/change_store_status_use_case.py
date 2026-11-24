from dataclasses import replace
from typing import ClassVar
from uuid import UUID

from application.store_repository import StoreRepository
from domain.store import Store
from domain.store_status import StoreStatus


class ChangeStoreStatusUseCase:
    ALLOWED_TRANSITIONS: ClassVar[dict[StoreStatus, set[StoreStatus]]] = {
        StoreStatus.PENDING: {StoreStatus.ACTIVE},
        StoreStatus.ACTIVE: {StoreStatus.BLOCKED},
        StoreStatus.BLOCKED: {StoreStatus.ACTIVE},
    }

    def __init__(self, repository: StoreRepository):
        self.repository = repository

    def execute(
        self,
        store_id: UUID,
        status: StoreStatus,
    ) -> Store:
        store = self.repository.get_by_id(store_id)

        if store is None:
            raise ValueError("Store not found")

        allowed_statuses = self.ALLOWED_TRANSITIONS[store.status]

        if status not in allowed_statuses:
            raise ValueError("Invalid store status transition")

        updated_store = replace(store, status=status)

        self.repository.update(updated_store)

        return updated_store
