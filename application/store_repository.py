from typing import Protocol
from uuid import UUID

from domain.store import Store


class StoreRepository(Protocol):
    def save(self, store: Store) -> None: ...

    def get_by_id(self, store_id: UUID) -> Store | None: ...

    def get_by_email(self, email: str) -> Store | None: ...

    def update(self, store: Store) -> None: ...
