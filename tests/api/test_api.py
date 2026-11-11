from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_recast_endpoint():
    purchase_ids = [uuid4() for _ in range(4)]

    client_id = uuid4()
    store_id = uuid4()

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
            "items": [
                {
                    "id": str(purchase_ids[0]),
                    "client_id": str(client_id),
                    "value": "10.00",
                },
                {
                    "id": str(purchase_ids[1]),
                    "client_id": str(client_id),
                    "value": "20.00",
                },
                {
                    "id": str(purchase_ids[2]),
                    "client_id": str(client_id),
                    "value": "30.00",
                },
                {
                    "id": str(purchase_ids[3]),
                    "client_id": str(client_id),
                    "value": "40.00",
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "items" in data
    assert len(data["items"]) == 4

    assert data["items"][0]["id"] == str(purchase_ids[0])
    assert data["items"][0]["client_id"] == str(client_id)


def test_recast_endpoint_preserves_purchase_ids():
    purchase_ids = [uuid4() for _ in range(4)]

    client_id = uuid4()
    store_id = uuid4()

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
            "items": [
                {
                    "id": str(purchase_ids[0]),
                    "client_id": str(client_id),
                    "value": "10.00",
                },
                {
                    "id": str(purchase_ids[1]),
                    "client_id": str(client_id),
                    "value": "20.00",
                },
                {
                    "id": str(purchase_ids[2]),
                    "client_id": str(client_id),
                    "value": "30.00",
                },
                {
                    "id": str(purchase_ids[3]),
                    "client_id": str(client_id),
                    "value": "40.00",
                },
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert [item["id"] for item in result] == [
        str(purchase_id) for purchase_id in purchase_ids
    ]


def test_recast_endpoint_preserves_client_id():
    client_id = uuid4()
    store_id = uuid4()

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "10.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "20.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "30.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "40.00",
                },
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert all(item["client_id"] == str(client_id) for item in result)


def test_recast_endpoint_returns_decimal_values():
    client_id = uuid4()
    store_id = uuid4()

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "10.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "20.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "30.00",
                },
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": "40.00",
                },
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    for item in result:
        Decimal(item["value"])


def test_recast_endpoint_requires_store_id():
    response = client.post(
        "/recast",
        json={
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(uuid4()),
                    "value": "10.00",
                }
                for _ in range(4)
            ]
        },
    )

    assert response.status_code == 422
