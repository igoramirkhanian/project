from decimal import Decimal
from uuid import uuid4

from application.calculate_purchases_use_case import (
    CalculatePurchasesUseCase,
)
from domain.purchase import Purchase


class FakeRecastService:

    def __init__(self):
        self.received_purchases = None

    def execute(self, purchases: list[Purchase]) -> list[Purchase]:
        self.received_purchases = purchases
        return purchases


def test_calculate_purchases_use_case_delegates_to_recast_service():
    purchases = [
        Purchase.create(
            client_id=uuid4(),
            store_id=uuid4(),
            value=Decimal(value),
        )
        for value in ("100.00", "200.00", "300.00", "400.00")
    ]

    service = FakeRecastService()
    use_case = CalculatePurchasesUseCase(service)

    result = use_case.execute(purchases)

    assert service.received_purchases is purchases
    assert result is purchases
