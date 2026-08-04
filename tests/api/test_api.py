# tests/api/test_api.py

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_recast_endpoint():

    response = client.post("/recast", json={"main_list": [10, 20, 30, 40]})

    assert response.status_code == 200

    data = response.json()

    assert "result" in data

    assert len(data["result"]) == 4
