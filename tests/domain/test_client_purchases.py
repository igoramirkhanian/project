from decimal import Decimal
from uuid import UUID

from domain.client import Client
from domain.purchase import Purchase


def test_client_can_have_multiple_purchases():
    client = Client.create()

    purchase_1 = Purchase.create(
        client_id=client.id,
        value=Decimal("100.00"),
    )
    purchase_2 = Purchase.create(
        client_id=client.id,
        value=Decimal("250.50"),
    )
    purchase_3 = Purchase.create(
        client_id=client.id,
        value=Decimal("75.25"),
    )

    assert purchase_1.client_id == client.id
    assert purchase_2.client_id == client.id
    assert purchase_3.client_id == client.id

    assert purchase_1.id != purchase_2.id
    assert purchase_1.id != purchase_3.id
    assert purchase_2.id != purchase_3.id

    assert purchase_1.value == Decimal("100.00")
    assert purchase_2.value == Decimal("250.50")
    assert purchase_3.value == Decimal("75.25")


def test_different_clients_have_different_ids():
    client_1 = Client.create()
    client_2 = Client.create()

    assert isinstance(client_1.id, UUID)
    assert isinstance(client_2.id, UUID)
    assert client_1.id != client_2.id
