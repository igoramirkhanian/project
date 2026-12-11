from typing import Protocol
from uuid import UUID

from domain.bonus_ledger_entry import BonusLedgerEntry


class BonusLedgerRepository(Protocol):
    def save_many(self, entries: list[BonusLedgerEntry]) -> None: ...

    def get_by_store(self, store_id: UUID) -> list[BonusLedgerEntry]: ...

    def is_store_initialized(self, store_id: UUID) -> bool: ...

    def mark_store_initialized(self, store_id: UUID) -> None: ...
