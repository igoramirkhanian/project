from decimal import Decimal

from config import MAX_PERCENTAGE
from domain.client import Client
from domain.distribution import DistributionLimiter
from domain.purchase import Purchase
from domain.store import Store


def test_limit_distribution():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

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


def test_redistribute_excess_proportionally():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal(100)),
        Purchase.create(client.id, store.id, Decimal(200)),
        Purchase.create(client.id, store.id, Decimal(300)),
        Purchase.create(client.id, store.id, Decimal(400)),
    ]

    result = limiter.apply_limits(
        purchases,
        [
            Decimal(50),
            Decimal(20),
            Decimal(30),
            Decimal(40),
        ],
    )

    assert [purchase.value for purchase in result] == [
        Decimal("25.00"),
        Decimal("25.56"),
        Decimal("38.33"),
        Decimal("51.11"),
    ]


def test_round_half_up():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client.id,
        store.id,
        Decimal(100),
    )

    result = limiter.apply_limits(
        [purchase],
        [Decimal("1.005")],
    )

    assert result[0].value == Decimal("1.01")


def test_redistribute_small_excess():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

    client = Client.create()
    store = Store.create()

    purchases = [Purchase.create(client.id, store.id, Decimal(100)) for _ in range(4)]

    result = limiter.apply_limits(
        purchases,
        [
            Decimal("25.50"),
            Decimal(24),
            Decimal(20),
            Decimal(10),
        ],
    )

    assert [purchase.value for purchase in result] == [
        Decimal("25.00"),
        Decimal("24.02"),
        Decimal("20.12"),
        Decimal("10.36"),
    ]


def test_redistribute_when_total_capacity_is_less_than_one():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal("1.00")) for _ in range(4)
    ]

    result = limiter.apply_limits(
        purchases,
        [
            Decimal("0.50"),
            Decimal("0.10"),
            Decimal("0.10"),
            Decimal("0.10"),
        ],
    )

    assert [purchase.value for purchase in result] == [
        Decimal("0.25"),
        Decimal("0.18"),
        Decimal("0.18"),
        Decimal("0.18"),
    ]


def test_does_not_redistribute_when_capacity_is_zero():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)
    client = Client.create()
    store = Store.create()

    purchases = [Purchase.create(client.id, store.id, Decimal(100)) for _ in range(4)]

    result = limiter.apply_limits(
        purchases,
        [
            Decimal(50),
            Decimal(50),
            Decimal(50),
            Decimal(50),
        ],
    )

    assert [purchase.value for purchase in result] == [
        Decimal("25.00"),
        Decimal("25.00"),
        Decimal("25.00"),
        Decimal("25.00"),
    ]


def test_does_not_exceed_limit_when_excess_is_greater_than_capacity():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)

    client = Client.create()
    store = Store.create()

    purchases = [
        Purchase.create(client.id, store.id, Decimal("100.00")) for _ in range(4)
    ]

    result = limiter.apply_limits(
        purchases,
        [
            Decimal("100.00"),
            Decimal("24.00"),
            Decimal("0.00"),
            Decimal("0.00"),
        ],
    )

    assert [purchase.value for purchase in result] == [
        Decimal("25.00"),
        Decimal("25.00"),
        Decimal("25.00"),
        Decimal("25.00"),
    ]

    assert all(
        purchase.value <= purchase.value * Decimal(0) + Decimal("25.00")
        for purchase in result
    )


def test_rounds_fractional_limit_down_to_preserve_maximum():
    limiter = DistributionLimiter(max_percentage=MAX_PERCENTAGE)
    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client.id,
        store.id,
        Decimal("1.02"),
    )

    result = limiter.apply_limits(
        [purchase],
        [Decimal("1.00")],
    )

    assert result[0].value == Decimal("0.25")
