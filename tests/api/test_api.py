from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app
from tests.api.helpers import create_active_store_with_api_key

client = TestClient(app)


def test_recast_endpoint(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    _, api_key = create_active_store_with_api_key(database_path)

    purchase_ids = [uuid4() for _ in range(4)]
    client_id = uuid4()

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(purchase_ids[index]),
                    "client_id": str(client_id),
                    "value": f"{(index + 1) * 10}.00",
                }
                for index in range(4)
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "items" in data
    assert len(data["items"]) == 4
    assert data["items"][0]["id"] == str(purchase_ids[0])
    assert data["items"][0]["client_id"] == str(client_id)


def test_recast_endpoint_preserves_purchase_ids(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    _, api_key = create_active_store_with_api_key(database_path)

    purchase_ids = [uuid4() for _ in range(4)]
    client_id = uuid4()

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(purchase_ids[index]),
                    "client_id": str(client_id),
                    "value": f"{(index + 1) * 10}.00",
                }
                for index in range(4)
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert [item["id"] for item in result] == [
        str(purchase_id) for purchase_id in purchase_ids
    ]


def test_recast_endpoint_preserves_client_id(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    _, api_key = create_active_store_with_api_key(database_path)

    client_id = uuid4()

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": f"{value}.00",
                }
                for value in (10, 20, 30, 40)
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    assert all(item["client_id"] == str(client_id) for item in result)


def test_recast_endpoint_returns_decimal_values(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    _, api_key = create_active_store_with_api_key(database_path)

    client_id = uuid4()

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": f"{value}.00",
                }
                for value in (10, 20, 30, 40)
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()["items"]

    for item in result:
        Decimal(item["value"])


def test_recast_endpoint_requires_api_key():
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


def test_register_store_endpoint(tmp_path, monkeypatch):

    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")
    from uuid import UUID

    response = client.post(
        "/stores",
        headers={"X-Admin-API-Key": "test-admin-secret"},
        json={
            "name": "Test Store",
            "email": "store@example.com",
            "phone": "+10000000000",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert UUID(data["id"])
    assert data["name"] == "Test Store"
    assert data["email"] == "store@example.com"
    assert data["phone"] == "+10000000000"
    assert data["status"] == "pending"
    assert data["created_at"] is not None


def test_register_store_endpoint_saves_store(
    tmp_path,
    monkeypatch,
):
    import sqlite3
    from contextlib import closing

    from fastapi.testclient import TestClient

    from api.main import app

    database_path = tmp_path / "purchases.db"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    with TestClient(app) as test_client:
        response = test_client.post(
            "/stores",
            headers={"X-Admin-API-Key": "test-admin-secret"},
            json={
                "name": "Saved Store",
                "email": "saved@example.com",
                "phone": "+10000000001",
            },
        )

    assert response.status_code == 201

    store_id = response.json()["id"]

    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute(
            """
            SELECT id, name, email, phone, status
            FROM stores
            WHERE id = ?
            """,
            (store_id,),
        ).fetchone()

    assert row == (
        store_id,
        "Saved Store",
        "saved@example.com",
        "+10000000001",
        "pending",
    )


def test_register_store_endpoint_requires_admin_api_key(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    response = client.post(
        "/stores",
        json={
            "name": "Unauthorized Store",
            "email": "unauthorized@example.com",
            "phone": "+10000000002",
        },
    )

    assert response.status_code == 401


def test_change_store_status_endpoint(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    admin_key = "test-admin-secret"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)

    headers = {"X-Admin-API-Key": admin_key}

    create_response = client.post(
        "/stores",
        headers=headers,
        json={
            "name": "Status Test Store",
            "email": "status@example.com",
            "phone": "+10000000003",
        },
    )

    assert create_response.status_code == 201

    store_id = create_response.json()["id"]

    response = client.patch(
        f"/stores/{store_id}/status",
        headers=headers,
        json={"status": "active"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == store_id
    assert response.json()["status"] == "active"


def test_change_store_status_endpoint_requires_admin_api_key(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    admin_key = "test-admin-secret"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)

    create_response = client.post(
        "/stores",
        headers={"X-Admin-API-Key": admin_key},
        json={
            "name": "Protected Store",
            "email": "protected@example.com",
            "phone": "+10000000004",
        },
    )

    assert create_response.status_code == 201

    store_id = create_response.json()["id"]

    response = client.patch(
        f"/stores/{store_id}/status",
        json={"status": "active"},
    )

    assert response.status_code == 401


def test_change_store_status_endpoint_returns_404_for_unknown_store(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    admin_key = "test-admin-secret"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)

    response = client.patch(
        f"/stores/{uuid4()}/status",
        headers={"X-Admin-API-Key": admin_key},
        json={"status": "active"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Store not found"


def test_change_store_status_endpoint_rejects_invalid_transition(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    admin_key = "test-admin-secret"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)

    create_response = client.post(
        "/stores",
        headers={"X-Admin-API-Key": admin_key},
        json={
            "name": "Invalid Transition Store",
            "email": "invalid-transition@example.com",
            "phone": "+10000000005",
        },
    )

    assert create_response.status_code == 201

    store_id = create_response.json()["id"]

    response = client.patch(
        f"/stores/{store_id}/status",
        headers={"X-Admin-API-Key": admin_key},
        json={"status": "blocked"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid store status transition"
