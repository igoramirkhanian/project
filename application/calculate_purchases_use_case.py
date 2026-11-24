from typing import Protocol

from domain.purchase import Purchase


class Recast(Protocol):

    def execute(self, purchases: list[Purchase]) -> list[Purchase]: ...


class CalculatePurchasesUseCase:

    def __init__(self, recast_service: Recast):
        self.recast_service = recast_service

    def execute(self, purchases: list[Purchase]) -> list[Purchase]:
        return self.recast_service.execute(purchases)
