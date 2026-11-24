from decimal import Decimal

from application.recast_service import RecastService
from config import MAX_PERCENTAGE
from domain.client import Client
from domain.purchase import Purchase
from domain.store import Store


class FakeCalculator:

    def __init__(self):
        self.received_scale_factor = None

    def calculate(self, purchases, scale_factor):
        self.received_scale_factor = scale_factor
        return purchases


def test_service_passes_scale_factor_to_calculator():
    calculator = FakeCalculator()

    service = RecastService(
        calculator=calculator,
        scale_factor=Decimal("0.2"),
        max_percentage=MAX_PERCENTAGE,
    )

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(10)),
        Purchase.create(client.id, store.id, Decimal(20)),
        Purchase.create(client.id, store.id, Decimal(30)),
        Purchase.create(client.id, store.id, Decimal(40)),
    ]

    service.execute(purchases)

    assert calculator.received_scale_factor == Decimal("0.2")
