import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from api.main import app
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def _prepare_rotation_environment(tmp_path, monkeypatch):
    database_path = tmp_path / "credential_rotation.db"
    encryption_key = Fernet.generate_key().decode()
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", encryption_key)
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-only-confirmation-pepper-32-bytes",
    )

    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)

    store = replace(
        Store.create(name="Test store", email="rotation@example.test"),
        status=StoreStatus.ACTIVE,
    )
    store_repository.save(store)

    old_api_key = secrets.token_urlsafe(32)
    old_credential = StoreCredential.create(
        store_id=store.id,
        key_hash=hashlib.sha256(old_api_key.encode()).hexdigest(),
    )
    credential_repository.save(old_credential)

    return database_path, encryption_key, store.id, old_api_key


def _read_confirmation_code(database_path, encryption_key):
    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute("""
            SELECT encrypted_payload
            FROM email_outbox
            ORDER BY created_at DESC
            LIMIT 1
            """).fetchone()

    assert row is not None

    payload = json.loads(
        Fernet(encryption_key.encode()).decrypt(row[0].encode()).decode()
    )
    assert payload["to"] == "rotation@example.test"

    code = payload["text"].rsplit(" ", 1)[-1]
    assert len(code) == 6
    assert code.isdigit()

    return code


def test_credential_rotation_replaces_old_key_and_is_idempotent(
    tmp_path,
    monkeypatch,
):
    database_path, encryption_key, store_id, old_api_key = (
        _prepare_rotation_environment(tmp_path, monkeypatch)
    )
    client = TestClient(app)

    new_api_key = secrets.token_urlsafe(32)
    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/rotation",
        headers={"X-API-Key": old_api_key},
        json={
            "operation_id": str(operation_id),
            "new_key_hash": hashlib.sha256(new_api_key.encode()).hexdigest(),
        },
    )

    assert create_response.status_code == 202
    assert create_response.json()["status"] == "pending"

    code = _read_confirmation_code(database_path, encryption_key)

    confirm_response = client.post(
        "/stores/credentials/rotation/confirm",
        json={
            "operation_id": str(operation_id),
            "code": code,
        },
    )

    assert confirm_response.status_code == 200
    credential_id = confirm_response.json()["credential_id"]
    assert confirm_response.json()["store_id"] == str(store_id)

    replay_response = client.post(
        "/stores/credentials/rotation/confirm",
        json={
            "operation_id": str(operation_id),
            "code": code,
        },
    )

    assert replay_response.status_code == 200
    assert replay_response.json()["credential_id"] == credential_id

    old_key_response = client.post(
        "/purchases",
        headers={"X-API-Key": old_api_key},
        json={"items": []},
    )
    new_key_response = client.post(
        "/purchases",
        headers={"X-API-Key": new_api_key},
        json={"items": []},
    )

    assert old_key_response.status_code == 401
    assert new_key_response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        credentials = connection.execute(
            """
            SELECT key_hash, revoked_at
            FROM store_credentials
            WHERE store_id = ?
            """,
            (str(store_id),),
        ).fetchall()

        active_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM store_credentials
            WHERE store_id = ? AND revoked_at IS NULL
            """,
            (str(store_id),),
        ).fetchone()[0]

    assert len(credentials) == 2
    assert active_count == 1
    assert all(
        revoked_at is not None
        for key_hash, revoked_at in credentials
        if key_hash == hashlib.sha256(old_api_key.encode()).hexdigest()
    )
    assert any(
        key_hash == hashlib.sha256(new_api_key.encode()).hexdigest()
        and revoked_at is None
        for key_hash, revoked_at in credentials
    )


def test_wrong_confirmation_code_does_not_revoke_old_key(
    tmp_path,
    monkeypatch,
):
    database_path, _encryption_key, store_id, old_api_key = (
        _prepare_rotation_environment(tmp_path, monkeypatch)
    )
    client = TestClient(app)

    new_api_key = secrets.token_urlsafe(32)
    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/rotation",
        headers={"X-API-Key": old_api_key},
        json={
            "operation_id": str(operation_id),
            "new_key_hash": hashlib.sha256(new_api_key.encode()).hexdigest(),
        },
    )

    assert create_response.status_code == 202

    confirm_response = client.post(
        "/stores/credentials/rotation/confirm",
        json={
            "operation_id": str(operation_id),
            "code": "000000",
        },
    )

    assert confirm_response.status_code == 400

    old_key_response = client.post(
        "/purchases",
        headers={"X-API-Key": old_api_key},
        json={"items": []},
    )
    assert old_key_response.status_code == 204

    with closing(sqlite3.connect(database_path)) as connection:
        active_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM store_credentials
            WHERE store_id = ? AND revoked_at IS NULL
            """,
            (str(store_id),),
        ).fetchone()[0]

    assert active_count == 1


def test_rotation_status_endpoint_checks_hash_and_reports_completion(
    tmp_path,
    monkeypatch,
):
    database_path, encryption_key, store_id, old_api_key = (
        _prepare_rotation_environment(tmp_path, monkeypatch)
    )
    client = TestClient(app)

    new_api_key = secrets.token_urlsafe(32)
    new_key_hash = hashlib.sha256(new_api_key.encode()).hexdigest()
    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/rotation",
        headers={"X-API-Key": old_api_key},
        json={
            "operation_id": str(operation_id),
            "new_key_hash": new_key_hash,
        },
    )
    assert create_response.status_code == 202

    status_response = client.post(
        "/stores/credentials/rotation/status",
        json={
            "operation_id": str(operation_id),
            "new_key_hash": new_key_hash,
        },
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "pending"

    mismatch_response = client.post(
        "/stores/credentials/rotation/status",
        json={
            "operation_id": str(operation_id),
            "new_key_hash": hashlib.sha256(b"wrong-key").hexdigest(),
        },
    )
    assert mismatch_response.status_code == 200
    assert mismatch_response.json()["status"] == "not_found"
    assert mismatch_response.json()["credential_id"] is None

    code = _read_confirmation_code(database_path, encryption_key)
    confirm_response = client.post(
        "/stores/credentials/rotation/confirm",
        json={
            "operation_id": str(operation_id),
            "code": code,
        },
    )
    assert confirm_response.status_code == 200

    completed_response = client.post(
        "/stores/credentials/rotation/status",
        json={
            "operation_id": str(operation_id),
            "new_key_hash": new_key_hash,
        },
    )
    assert completed_response.status_code == 200
    assert completed_response.json()["status"] == "completed"
    assert completed_response.json()["credential_id"] == (
        confirm_response.json()["credential_id"]
    )
    assert completed_response.json()["store_id"] == str(store_id)


def test_create_credential_rotation_returns_400_when_request_is_none(
    tmp_path,
    monkeypatch,
):
    from unittest.mock import Mock

    from api.credential_rotation_dependencies import (
        get_create_credential_rotation_request_use_case,
    )

    _database_path, _encryption_key, _store_id, old_api_key = (
        _prepare_rotation_environment(tmp_path, monkeypatch)
    )

    use_case = Mock()
    use_case.execute.return_value = None

    monkeypatch.setitem(
        app.dependency_overrides,
        get_create_credential_rotation_request_use_case,
        lambda: use_case,
    )

    client = TestClient(app)
    response = client.post(
        "/stores/credentials/rotation",
        headers={"X-API-Key": old_api_key},
        json={
            "operation_id": str(uuid4()),
            "new_key_hash": hashlib.sha256(b"new-key").hexdigest(),
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == ("Unable to create credential rotation request")
    use_case.execute.assert_called_once()
