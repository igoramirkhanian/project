from typing import Protocol
from uuid import UUID

from domain.client_bonus_balance import ClientBonusBalance


class ClientBonusBalanceRepository(Protocol):
    def save_many(self, balances: list[ClientBonusBalance]) -> None: ...

    def get_by_store(
        self,
        store_id: UUID,
    ) -> list[ClientBonusBalance]: ...
