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


def test_store_full_lifecycle_e2e(tmp_path, monkeypatch):
    import os
    from decimal import Decimal
    from pathlib import Path
    from uuid import uuid4

    persistent_path = os.getenv("E2E_DATABASE_PATH")
    values_raw = os.getenv("E2E_PURCHASE_VALUES", "100,200,300,400")
    purchase_values = [Decimal(value.strip()) for value in values_raw.split(",")]

    assert purchase_values, "E2E_PURCHASE_VALUES must contain at least one value"
    assert all(
        value > 0 for value in purchase_values
    ), "All purchase values must be greater than zero"

    database_path = (
        Path(persistent_path) if persistent_path else tmp_path / "purchases.db"
    )

    if persistent_path:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        database_path.unlink(missing_ok=True)

    admin_key = "test-admin-secret"

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)

    admin_headers = {"X-Admin-API-Key": admin_key}

    register_response = client.post(
        "/stores",
        headers=admin_headers,
        json={
            "name": "E2E Store",
            "email": "e2e@example.com",
            "phone": "+10000000000",
        },
    )

    assert register_response.status_code == 201
    store_id = register_response.json()["id"]
    assert register_response.json()["status"] == "pending"

    activate_response = client.patch(
        f"/stores/{store_id}/status",
        headers=admin_headers,
        json={"status": "active"},
    )

    assert activate_response.status_code == 200
    assert activate_response.json()["status"] == "active"

    credential_response = client.post(
        f"/stores/{store_id}/credentials",
        headers=admin_headers,
    )

    assert credential_response.status_code == 201
    api_key = credential_response.json()["secret_key"]
    store_headers = {"X-API-Key": api_key}

    client_id = uuid4()

    purchases = [
        {
            "id": str(uuid4()),
            "client_id": str(client_id),
            "value": str(value),
        }
        for value in purchase_values
    ]

    for purchase in purchases:
        response = client.post(
            "/purchases",
            headers=store_headers,
            json={"items": [purchase]},
        )
        assert response.status_code == 204

    purchases_response = client.get(
        "/purchases",
        headers=store_headers,
    )

    assert purchases_response.status_code == 200
    items = purchases_response.json()["items"]

    assert len(items) == len(purchases)
    assert {item["id"] for item in items} == {purchase["id"] for purchase in purchases}
    assert all(item["client_id"] == str(client_id) for item in items)

    total_accrued = sum(
        (Decimal(item["accrued_amount"]) for item in items),
        Decimal(0),
    )

    assert total_accrued > 0


def test_create_store_credential_returns_404_for_missing_store(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    response = client.post(
        f"/stores/{uuid4()}/credentials",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Store not found"


def test_create_store_credential_returns_400_for_inactive_store(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    register_response = client.post(
        "/stores",
        headers={"X-Admin-API-Key": "test-admin-secret"},
        json={
            "name": "Inactive Store",
            "email": "inactive@example.com",
            "phone": "+10000000002",
        },
    )

    assert register_response.status_code == 201
    store_id = register_response.json()["id"]

    response = client.post(
        f"/stores/{store_id}/credentials",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Store is not active"


def test_revoke_store_credential_endpoint(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    store_id, _ = create_active_store_with_api_key(database_path)

    create_response = client.post(
        f"/stores/{store_id}/credentials",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert create_response.status_code == 201
    credential_id = create_response.json()["credential_id"]

    revoke_response = client.delete(
        f"/stores/{store_id}/credentials/{credential_id}",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert revoke_response.status_code == 204
    assert revoke_response.content == b""

    repeated_response = client.delete(
        f"/stores/{store_id}/credentials/{credential_id}",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert repeated_response.status_code == 400
    assert repeated_response.json()["detail"] == "Credential already revoked"


def test_revoke_store_credential_returns_404_for_missing_credential(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    store_id, _ = create_active_store_with_api_key(database_path)

    response = client.delete(
        f"/stores/{store_id}/credentials/{uuid4()}",
        headers={"X-Admin-API-Key": "test-admin-secret"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Credential not found"


def _create_pending_registration_for_confirmation(database_path):
    import hashlib
    from datetime import UTC, datetime, timedelta

    from domain.store_registration_request import StoreRegistrationRequest
    from infrastructure.sqlite_store_registration_request_repository import (
        SQLiteStoreRegistrationRequestRepository,
    )
    from infrastructure.sqlite_store_repository import SQLiteStoreRepository

    SQLiteStoreRepository(database_path)
    repository = SQLiteStoreRegistrationRequestRepository(database_path)

    token = "test-registration-confirmation-token"
    now = datetime.now(UTC)

    request = StoreRegistrationRequest.create(
        name="Confirmation Test Store",
        email="confirmation@example.com",
        phone="+10000000000",
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        token_expires_at=now + timedelta(minutes=30),
        expires_at=now + timedelta(hours=24),
    )

    repository.save(request)

    return token, request.id, repository


def test_confirm_store_registration_endpoint_creates_active_store(
    tmp_path,
    monkeypatch,
):
    from infrastructure.sqlite_store_repository import SQLiteStoreRepository

    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    token, request_id, registration_repository = (
        _create_pending_registration_for_confirmation(database_path)
    )

    response = client.post(
        "/stores/registration/confirm",
        json={"token": token},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["secret_key"]
    assert data["credential_id"]
    assert data["store_id"]
    assert data["created_at"]

    request = registration_repository.get_by_id(request_id)

    assert request is not None
    assert request.status.value == "verified"
    assert str(request.store_id) == data["store_id"]
    assert request.verified_at is not None
    assert request.store_id is not None

    store = SQLiteStoreRepository(database_path).get_by_id(request.store_id)

    assert store is not None
    assert store.status.value == "active"
    assert store.email == "confirmation@example.com"


def test_confirm_store_registration_endpoint_rejects_invalid_token(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    response = client.post(
        "/stores/registration/confirm",
        json={"token": "invalid-confirmation-token"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired confirmation token"


def test_confirm_store_registration_endpoint_rejects_reused_token(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    token, _, _ = _create_pending_registration_for_confirmation(database_path)

    first_response = client.post(
        "/stores/registration/confirm",
        json={"token": token},
    )

    assert first_response.status_code == 200

    second_response = client.post(
        "/stores/registration/confirm",
        json={"token": token},
    )

    assert second_response.status_code == 400
    assert second_response.json()["detail"] == ("Invalid or expired confirmation token")


def test_confirm_store_registration_endpoint_requires_token():
    response = client.post(
        "/stores/registration/confirm",
        json={},
    )

    assert response.status_code == 422
