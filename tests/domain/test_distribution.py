from decimal import Decimal

from domain.client import Client
from domain.distribution import DistributionLimiter
from domain.purchase import Purchase
from domain.store import Store


def test_limit_distribution():
    limiter = DistributionLimiter(max_percentage=Decimal("0.25"))

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(100)),
        Purchase.create(client.id, store.id, Decimal(100)),
        Purchase.create(client.id, store.id, Decimal(100)),
        Purchase.create(client.id, store.id, Decimal(100)),
    ]

    calculated = [
        Decimal(50),
        Decimal(20),
        Decimal(20),
        Decimal(10),
    ]

    result = limiter.apply_limits(
        purchases,
        calculated,
    )

    assert len(result) == 4

    assert result[0].id == purchases[0].id
    assert result[0].client_id == client.id
    assert result[0].store_id == store.id

    for purchase in result:
        assert purchase.value <= Decimal("25.00")
        assert purchase.client_id == client.id
        assert purchase.store_id == store.id
