from typing import Protocol
from uuid import UUID


class StoreDeletionRepository(Protocol):
    def delete_store(self, store_id: UUID) -> bool:
        """Delete a store and its related data."""
        ...
