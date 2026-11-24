from decimal import Decimal

from application.recast_service import RecastService
from config import MAX_PERCENTAGE, SCALE_FACTOR
from domain.client import Client
from domain.purchase import Purchase
from domain.store import Store
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_recast_service():
    calculator = NumpyDaskDistributionCalculator()
    service = RecastService(
        calculator=calculator,
        scale_factor=SCALE_FACTOR,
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

    result = service.execute(purchases)

    assert len(result) == 4
    assert all(isinstance(purchase, Purchase) for purchase in result)


def test_recast_service_preserves_purchase_identity():
    calculator = NumpyDaskDistributionCalculator()
    service = RecastService(
        calculator=calculator,
        scale_factor=SCALE_FACTOR,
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

    result = service.execute(purchases)

    assert [item.id for item in result] == [item.id for item in purchases]


def test_recast_service_preserves_client_id():
    calculator = NumpyDaskDistributionCalculator()
    service = RecastService(
        calculator=calculator,
        scale_factor=SCALE_FACTOR,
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

    result = service.execute(purchases)

    assert all(item.client_id == client.id for item in result)
    assert all(item.store_id == store.id for item in result)


def test_recast_service_returns_decimal_values():
    calculator = NumpyDaskDistributionCalculator()
    service = RecastService(
        calculator=calculator,
        scale_factor=SCALE_FACTOR,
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

    result = service.execute(purchases)

    assert all(isinstance(item.value, Decimal) for item in result)
