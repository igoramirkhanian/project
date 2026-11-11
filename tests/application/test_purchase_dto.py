from decimal import Decimal
from uuid import uuid4

from application.dto.purchase_dto import (
    PurchaseRequest,
    PurchaseResponse,
    RecastRequest,
    RecastResponse,
)


def test_purchase_request_dto():
    purchase_id = uuid4()
    client_id = uuid4()

    dto = PurchaseRequest(
        id=purchase_id,
        client_id=client_id,
        value=Decimal("100.00"),
    )

    assert dto.id == purchase_id
    assert dto.client_id == client_id
    assert dto.value == Decimal("100.00")


def test_recast_request_dto():
    purchase_id = uuid4()
    client_id = uuid4()
    store_id = uuid4()

    request = RecastRequest(
        store_id=store_id,
        items=[
            PurchaseRequest(
                id=purchase_id,
                client_id=client_id,
                value=Decimal("50.00"),
            )
        ],
    )

    assert len(request.items) == 1
    assert request.items[0].id == purchase_id
    assert request.items[0].client_id == client_id
    assert request.store_id == store_id


def test_purchase_response_dto():
    purchase_id = uuid4()
    client_id = uuid4()

    response = PurchaseResponse(
        id=purchase_id,
        client_id=client_id,
        value=Decimal("25.00"),
    )

    assert response.id == purchase_id
    assert response.client_id == client_id
    assert response.value == Decimal("25.00")


def test_recast_response_dto():
    purchase_id = uuid4()
    client_id = uuid4()

    response = RecastResponse(
        items=[
            PurchaseResponse(
                id=purchase_id,
                client_id=client_id,
                value=Decimal("10.00"),
            )
        ]
    )

    assert len(response.items) == 1
    assert response.items[0].id == purchase_id
    assert response.items[0].client_id == client_id
