from decimal import Decimal
from uuid import UUID, uuid4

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


def test_new_purchase_has_zero_accrued_amount():
    purchase = Purchase.create(
        client_id=Client.create().id,
        store_id=Store.create().id,
        value=Decimal("100.00"),
    )

    assert purchase.accrued_amount == Decimal("0.00")


def test_new_purchase_has_active_status():
    from domain.purchase_status import PurchaseStatus

    purchase = Purchase.create(
        client_id=Client.create().id,
        store_id=Store.create().id,
        value=Decimal("100.00"),
    )

    assert purchase.status == PurchaseStatus.ACTIVE


def test_purchase_can_have_completed_status():
    from domain.purchase_status import PurchaseStatus

    purchase = Purchase(
        id=uuid4(),
        client_id=Client.create().id,
        store_id=Store.create().id,
        value=Decimal("100.00"),
        accrued_amount=Decimal("25.00"),
        status=PurchaseStatus.COMPLETED,
    )

    assert purchase.status == PurchaseStatus.COMPLETED


def test_purchase_accrued_amount_uses_decimal():
    purchase = Purchase.create(
        client_id=Client.create().id,
        store_id=Store.create().id,
        value=Decimal("100.00"),
    )

    assert isinstance(purchase.accrued_amount, Decimal)
