import hashlib
import secrets
from dataclasses import replace

from fastapi.testclient import TestClient

from api.main import app
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def _prepare_login_environment(tmp_path, monkeypatch):
    database_path = tmp_path / "store_login.db"

    monkeypatch.setenv(
        "PURCHASES_DATABASE_PATH",
        str(database_path),
    )

    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)

    store = replace(
        Store.create(
            name="Test store",
            email="login@example.test",
        ),
        status=StoreStatus.ACTIVE,
    )
    store_repository.save(store)

    api_key = secrets.token_urlsafe(32)

    credential = StoreCredential.create(
        store_id=store.id,
        key_hash=hashlib.sha256(api_key.encode()).hexdigest(),
    )
    credential_repository.save(credential)

    return store.id, credential.id, api_key


def test_store_login_returns_success_without_exposing_api_key(
    tmp_path,
    monkeypatch,
):
    store_id, credential_id, api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    client = TestClient(app)

    response = client.post(
        "/stores/login",
        json={
            "email": "login@example.test",
            "api_key": api_key,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "store_id": str(store_id),
        "credential_id": str(credential_id),
        "message": "Вход выполнен!",
    }

    assert api_key not in response.text
    assert "secret_key" not in response.json()
    assert "api_key" not in response.json()


def test_store_login_rejects_unknown_email(tmp_path, monkeypatch):
    _store_id, _credential_id, api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    client = TestClient(app)

    response = client.post(
        "/stores/login",
        json={
            "email": "unknown@example.test",
            "api_key": api_key,
        },
    )

    assert response.status_code == 401


def test_store_login_rejects_wrong_api_key(tmp_path, monkeypatch):
    _store_id, _credential_id, _api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    client = TestClient(app)

    response = client.post(
        "/stores/login",
        json={
            "email": "login@example.test",
            "api_key": "wrong-api-key",
        },
    )

    assert response.status_code == 401


def test_store_login_rejects_revoked_api_key(tmp_path, monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime

    _store_id, credential_id, api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    database_path = tmp_path / "store_login.db"
    credential_repository = SQLiteStoreCredentialRepository(database_path)

    credential = credential_repository.get_by_id(credential_id)
    assert credential is not None

    credential_repository.update(replace(credential, revoked_at=datetime.now(UTC)))

    client = TestClient(app)
    response = client.post(
        "/stores/login",
        json={
            "email": "login@example.test",
            "api_key": api_key,
        },
    )

    assert response.status_code == 401


def test_store_login_rejects_inactive_store(tmp_path, monkeypatch):
    store_id, _credential_id, api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    database_path = tmp_path / "store_login.db"
    store_repository = SQLiteStoreRepository(database_path)

    store = store_repository.get_by_id(store_id)
    assert store is not None

    store_repository.update(replace(store, status=StoreStatus.PENDING))

    client = TestClient(app)
    response = client.post(
        "/stores/login",
        json={
            "email": "login@example.test",
            "api_key": api_key,
        },
    )

    assert response.status_code == 401


def test_store_login_normalizes_email(tmp_path, monkeypatch):
    store_id, credential_id, api_key = _prepare_login_environment(
        tmp_path,
        monkeypatch,
    )
    client = TestClient(app)

    response = client.post(
        "/stores/login",
        json={
            "email": "  LOGIN@EXAMPLE.TEST  ",
            "api_key": api_key,
        },
    )

    assert response.status_code == 200
    assert response.json()["store_id"] == str(store_id)
    assert response.json()["credential_id"] == str(credential_id)
    assert response.json()["message"] == "Вход выполнен!"
