# tests/api/test_api.py

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_recast_endpoint():

    response = client.post(
        "/recast",
        json={
            "items": [
                {"id": "user_1", "value": "10.00"},
                {"id": "user_2", "value": "20.00"},
                {"id": "user_3", "value": "30.00"},
                {"id": "user_4", "value": "40.00"},
            ]
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "items" in data

    assert len(data["items"]) == 4

    assert data["items"][0]["id"] == "user_1"
