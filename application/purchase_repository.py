from typing import Protocol
from uuid import UUID

from domain.purchase import Purchase


class AddPurchasesRepository(Protocol):
    def add_new(self, purchases: list[Purchase]) -> int: ...


class StorePurchasesRepository(Protocol):
    def get_by_store(self, store_id: UUID) -> list[Purchase]: ...


class ActiveStorePurchasesRepository(Protocol):
    def get_active_by_store(self, store_id: UUID) -> list[Purchase]: ...


class AccrualsRepository(Protocol):
    def get_by_ids(self, ids: list[UUID]) -> list[Purchase]: ...

    def update_accruals(self, purchases: list[Purchase]) -> None: ...
