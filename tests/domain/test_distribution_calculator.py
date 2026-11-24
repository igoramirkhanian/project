from decimal import Decimal

from config import SCALE_FACTOR
from domain.client import Client
from domain.purchase import Purchase
from domain.store import Store
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_distribution_calculator_works_with_purchase():
    calculator = NumpyDaskDistributionCalculator()

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(10)),
        Purchase.create(client.id, store.id, Decimal(20)),
        Purchase.create(client.id, store.id, Decimal(30)),
        Purchase.create(client.id, store.id, Decimal(40)),
    ]

    result = calculator.calculate(purchases, SCALE_FACTOR)

    assert len(result) == len(purchases)
    assert all(isinstance(purchase, Purchase) for purchase in result)
    assert all(purchase.store_id == store.id for purchase in result)


def test_distribution_calculator_preserves_purchase_ids():
    calculator = NumpyDaskDistributionCalculator()

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(10)),
        Purchase.create(client.id, store.id, Decimal(20)),
        Purchase.create(client.id, store.id, Decimal(30)),
        Purchase.create(client.id, store.id, Decimal(40)),
    ]

    result = calculator.calculate(purchases, SCALE_FACTOR)

    assert [purchase.id for purchase in result] == [
        purchase.id for purchase in purchases
    ]
    assert all(purchase.store_id == store.id for purchase in result)
