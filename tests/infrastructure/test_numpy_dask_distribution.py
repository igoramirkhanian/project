from decimal import Decimal

import pytest

from config import SCALE_FACTOR
from domain.client import Client
from domain.purchase import Purchase
from domain.store import Store
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_numpy_dask_calculator():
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

    assert len(result) == 4
    assert all(isinstance(item, Purchase) for item in result)


def test_calculator_preserves_purchase_ids():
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

    assert result[0].id == purchases[0].id
    assert result[3].id == purchases[3].id


def test_calculator_preserves_client_ids():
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

    assert all(purchase.client_id == client.id for purchase in result)


def test_calculator_preserves_store_ids():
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

    assert all(purchase.store_id == store.id for purchase in result)


def test_calculator_returns_decimal_values():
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

    assert all(isinstance(purchase.value, Decimal) for purchase in result)


def test_calculator_rejects_small_list():
    calculator = NumpyDaskDistributionCalculator()
    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(10)),
        Purchase.create(client.id, store.id, Decimal(20)),
        Purchase.create(client.id, store.id, Decimal(30)),
    ]

    with pytest.raises(ValueError):
        calculator.calculate(purchases, SCALE_FACTOR)
