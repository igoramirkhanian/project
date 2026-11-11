from decimal import Decimal
from uuid import uuid4

from application.dto.purchase_dto import PurchaseRequest
from application.dto.purchase_mapper import (
    to_domain,
    to_response,
)
from domain.purchase import Purchase


def test_to_domain_mapper():
    purchase_id = uuid4()
    client_id = uuid4()
    store_id = uuid4()

    dto = PurchaseRequest(
        id=purchase_id,
        client_id=client_id,
        value=Decimal("100.00"),
    )

    purchase = to_domain(dto, store_id)

    assert isinstance(purchase, Purchase)
    assert purchase.id == purchase_id
    assert purchase.client_id == client_id
    assert purchase.store_id == store_id
    assert purchase.value == Decimal("100.00")


def test_to_response_mapper():
    purchase_id = uuid4()
    client_id = uuid4()
    store_id = uuid4()

    purchase = Purchase(
        id=purchase_id,
        client_id=client_id,
        store_id=store_id,
        value=Decimal("200.00"),
    )

    response = to_response(purchase)

    assert response.id == purchase_id
    assert response.client_id == client_id
    assert response.value == Decimal("200.00")
