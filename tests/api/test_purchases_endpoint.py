import sqlite3
from contextlib import closing
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app
from tests.api.helpers import create_active_store_with_api_key


def test_purchases_endpoint_saves_only_new_ids(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    store_id, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    purchase_id = uuid4()
    client_id = uuid4()
    new_purchase_id = uuid4()

    first_response = client.post(
        "/purchases",
        headers={"X-API-Key": api_key},
        json={
            "store_id": str(uuid4()),
            "items": [
                {
                    "id": str(purchase_id),
                    "client_id": str(client_id),
                    "value": "100.00",
                }
            ],
        },
    )

    assert first_response.status_code == 204

    second_response = client.post(
        "/purchases",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(purchase_id),
                    "client_id": str(client_id),
                    "value": "200.00",
                },
                {
                    "id": str(new_purchase_id),
                    "client_id": str(client_id),
                    "value": "300.00",
                },
            ],
        },
    )

    assert second_response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        rows = connection.execute(
            "SELECT id, client_id, store_id, value FROM purchases ORDER BY value"
        ).fetchall()

    assert rows == [
        (str(purchase_id), str(client_id), str(store_id), "100.00"),
        (str(new_purchase_id), str(client_id), str(store_id), "300.00"),
    ]


def test_recast_endpoint_does_not_save_purchases(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    client_id = uuid4()

    response = client.post(
        "/recast",
        headers={"X-API-Key": api_key},
        json={
            "items": [
                {
                    "id": str(uuid4()),
                    "client_id": str(client_id),
                    "value": str(value),
                }
                for value in (10, 20, 30, 40)
            ],
        },
    )

    assert response.status_code == 200

    with closing(sqlite3.connect(database_path)) as connection:
        table = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'purchases'
            """).fetchone()

    assert table is None


def test_purchases_endpoint_accepts_empty_list(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    response = client.post(
        "/purchases",
        headers={"X-API-Key": api_key},
        json={"items": []},
    )

    assert response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        count = connection.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]

    assert count == 0


def test_first_purchase_starts_accrual_cycle(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    store_id, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    purchase = {
        "id": str(uuid4()),
        "client_id": str(uuid4()),
        "value": "100",
    }

    response = client.post(
        "/purchases",
        headers={"X-API-Key": api_key},
        json={"items": [purchase]},
    )

    assert response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        rows = connection.execute(
            "SELECT accrued_amount FROM purchases WHERE store_id = ?",
            (str(store_id),),
        ).fetchall()

    assert len(rows) == 1
    assert Decimal(str(rows[0][0])) > 0


def test_idempotency_key_prevents_repeated_calculation(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    headers = {
        "X-API-Key": api_key,
        "Idempotency-Key": "request-001",
    }
    payload = {
        "items": [
            {
                "id": str(uuid4()),
                "client_id": str(uuid4()),
                "value": "100.00",
            }
        ]
    }

    first_response = client.post(
        "/purchases",
        headers=headers,
        json=payload,
    )
    second_response = client.post(
        "/purchases",
        headers=headers,
        json=payload,
    )

    assert first_response.status_code == 204
    assert second_response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        calculation_count = connection.execute(
            "SELECT COUNT(*) FROM bonus_calculations"
        ).fetchone()[0]
        purchase_count = connection.execute(
            "SELECT COUNT(*) FROM purchases"
        ).fetchone()[0]

    assert calculation_count == 1
    assert purchase_count == 1


def test_idempotency_key_rejects_different_request(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    purchase_id = str(uuid4())
    client_id = str(uuid4())
    headers = {
        "X-API-Key": api_key,
        "Idempotency-Key": "request-002",
    }

    first_response = client.post(
        "/purchases",
        headers=headers,
        json={
            "items": [
                {
                    "id": purchase_id,
                    "client_id": client_id,
                    "value": "100.00",
                }
            ]
        },
    )

    second_response = client.post(
        "/purchases",
        headers=headers,
        json={
            "items": [
                {
                    "id": purchase_id,
                    "client_id": client_id,
                    "value": "200.00",
                }
            ]
        },
    )

    assert first_response.status_code == 204
    assert second_response.status_code == 409

    with closing(sqlite3.connect(database_path)) as connection:
        purchase = connection.execute(
            "SELECT value FROM purchases WHERE id = ?",
            (purchase_id,),
        ).fetchone()
        calculation_count = connection.execute(
            "SELECT COUNT(*) FROM bonus_calculations"
        ).fetchone()[0]

    assert purchase == ("100.00",)
    assert calculation_count == 1


def test_idempotency_key_is_registered_when_no_new_purchases(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    _, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    purchase_id = str(uuid4())
    client_id = str(uuid4())

    initial_response = client.post(
        "/purchases",
        headers={
            "X-API-Key": api_key,
            "Idempotency-Key": "initial-request",
        },
        json={
            "items": [
                {
                    "id": purchase_id,
                    "client_id": client_id,
                    "value": "100.00",
                }
            ]
        },
    )

    no_op_response = client.post(
        "/purchases",
        headers={
            "X-API-Key": api_key,
            "Idempotency-Key": "no-op-request",
        },
        json={
            "items": [
                {
                    "id": purchase_id,
                    "client_id": client_id,
                    "value": "100.00",
                }
            ]
        },
    )

    conflict_response = client.post(
        "/purchases",
        headers={
            "X-API-Key": api_key,
            "Idempotency-Key": "no-op-request",
        },
        json={
            "items": [
                {
                    "id": purchase_id,
                    "client_id": client_id,
                    "value": "150.00",
                }
            ]
        },
    )

    assert initial_response.status_code == 204
    assert no_op_response.status_code == 204
    assert conflict_response.status_code == 409

    with closing(sqlite3.connect(database_path)) as connection:
        calculation_count = connection.execute(
            "SELECT COUNT(*) FROM bonus_calculations"
        ).fetchone()[0]

    assert calculation_count == 2
