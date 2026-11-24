import sqlite3
from contextlib import closing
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


def test_fourth_purchase_starts_accrual_cycle(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    store_id, api_key = create_active_store_with_api_key(database_path)
    client = TestClient(app)

    client_id = uuid4()

    purchases = [
        {
            "id": str(uuid4()),
            "client_id": str(client_id),
            "value": str(value),
        }
        for value in (100, 200, 300, 400)
    ]

    for purchase in purchases[:3]:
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

    assert len(rows) == 3
    assert all(float(row[0]) == 0 for row in rows)

    response = client.post(
        "/purchases",
        headers={"X-API-Key": api_key},
        json={"items": [purchases[3]]},
    )

    assert response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        rows = connection.execute(
            """
            SELECT accrued_amount
            FROM purchases
            WHERE store_id = ?
            ORDER BY value
            """,
            (str(store_id),),
        ).fetchall()

    assert len(rows) == 4
    assert sum(float(row[0]) for row in rows) > 0
