from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app


def test_recast_full_integration_flow():
    client = TestClient(app)

    client_id = uuid4()
    store_id = uuid4()

    purchase_values = [
        Decimal("10.00"),
        Decimal("20.00"),
        Decimal("30.00"),
        Decimal("40.00"),
    ]

    purchase_ids = [uuid4() for _ in purchase_values]

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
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

    # API должен успешно обработать запрос.
    assert response.status_code == 200

    result = response.json()["items"]

    # Количество покупок не должно измениться.
    assert len(result) == len(purchase_values)

    for item, purchase_id, original_value in zip(
        result,
        purchase_ids,
        purchase_values,
    ):
        # Идентификаторы должны сохраниться.
        assert item["id"] == str(purchase_id)
        assert item["client_id"] == str(client_id)

        # Результат должен быть числом.
        actual_value = Decimal(item["value"])

        # Результат не должен быть отрицательным.
        assert actual_value >= Decimal(0)

        # Максимум распределения — 25% стоимости покупки.
        max_allowed = original_value * Decimal("0.25")

        assert actual_value <= max_allowed


def test_recast_with_zero_value_purchase():
    client = TestClient(app)

    client_id = uuid4()
    store_id = uuid4()

    values = [
        Decimal("0.00"),
        Decimal("20.00"),
        Decimal("30.00"),
        Decimal("40.00"),
    ]

    purchase_ids = [uuid4() for _ in values]

    response = client.post(
        "/recast",
        json={
            "store_id": str(store_id),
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

    # Покупка с нулевой стоимостью должна остаться нулевой.
    assert result[0]["id"] == str(purchase_ids[0])
    assert Decimal(result[0]["value"]) == Decimal("0.00")

    # Все результаты должны соблюдать лимит 25%.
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
