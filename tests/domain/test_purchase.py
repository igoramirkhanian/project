from decimal import Decimal
from uuid import UUID

from domain.client import Client
from domain.purchase import Purchase
from domain.store import Store


def test_create_purchase_generates_uuid():
    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("100.00"),
    )

    assert isinstance(purchase.id, UUID)


def test_purchase_belongs_to_client():
    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("100.00"),
    )

    assert purchase.client_id == client.id


def test_purchase_belongs_to_store():
    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("100.00"),
    )

    assert purchase.store_id == store.id


def test_purchase_uses_decimal():
    client = Client.create()
    store = Store.create()

    purchase = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("100.00"),
    )

    assert isinstance(purchase.value, Decimal)


def test_purchase_has_own_id():
    client = Client.create()
    store = Store.create()

    purchase_1 = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("100.00"),
    )
    purchase_2 = Purchase.create(
        client_id=client.id,
        store_id=store.id,
        value=Decimal("200.00"),
    )

    assert purchase_1.id != purchase_2.id
    assert purchase_1.client_id == purchase_2.client_id
    assert purchase_1.store_id == purchase_2.store_id
