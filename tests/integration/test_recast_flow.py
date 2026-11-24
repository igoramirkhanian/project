from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app
from tests.api.helpers import create_active_store_with_api_key


def test_recast_full_integration_flow(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)

    client = TestClient(app)

    client_id = uuid4()
    purchase_values = [
        Decimal("10.00"),
        Decimal("20.00"),
        Decimal("30.00"),
        Decimal("40.00"),
    ]

    purchase_ids = [uuid4() for _ in purchase_values]

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(purchase_id),
                    "client_id": str(client_id),
                    "value": str(value),
                }
                for purchase_id, value in zip(
                    purchase_ids,
                    purchase_values,
                )
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert len(result) == len(purchase_values)

    for item, purchase_id, original_value in zip(
        result,
        purchase_ids,
        purchase_values,
    ):
        assert item["id"] == str(purchase_id)
        assert item["client_id"] == str(client_id)

        actual_value = Decimal(item["value"])

        assert actual_value >= Decimal(0)

        max_allowed = original_value * Decimal("0.25")

        assert actual_value <= max_allowed


def test_recast_with_zero_value_purchase(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)

    client = TestClient(app)

    client_id = uuid4()

    values = [
        Decimal("0.00"),
        Decimal("20.00"),
        Decimal("30.00"),
        Decimal("40.00"),
    ]

    purchase_ids = [uuid4() for _ in values]

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(purchase_id),
                    "client_id": str(client_id),
                    "value": str(value),
                }
                for purchase_id, value in zip(
                    purchase_ids,
                    values,
                )
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert len(result) == len(values)

    assert result[0]["id"] == str(purchase_ids[0])
    assert Decimal(result[0]["value"]) == Decimal("0.00")

    for item, original_value in zip(result, values):
        actual_value = Decimal(item["value"])

        assert actual_value >= Decimal("0.00")
        assert actual_value <= original_value * Decimal("0.25")


def test_recast_preserves_store_id():
    from application.dto.purchase_dto import PurchaseRequest
    from application.dto.purchase_mapper import to_domain
    from domain.store import Store

    client_id = uuid4()
    store = Store.create()

    requests = [
        PurchaseRequest(
            id=uuid4(),
            client_id=client_id,
            value=Decimal(value),
        )
        for value in ("10.00", "20.00", "30.00", "40.00")
    ]

    purchases = [to_domain(item, store.id) for item in requests]

    assert all(purchase.store_id == store.id for purchase in purchases)
