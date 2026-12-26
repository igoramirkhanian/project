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
from infrastructure.sqlite_credential_recovery_repository import (
    SQLiteCredentialRecoveryRepository,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


def _prepare_recovery_environment(tmp_path, monkeypatch):
    database_path = tmp_path / "credential_recovery.db"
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
        Store.create(name="Recovery test store", email="recovery@example.test"),
        status=StoreStatus.ACTIVE,
    )
    store_repository.save(store)

    old_api_key = secrets.token_urlsafe(32)
    credential_repository.save(
        StoreCredential.create(
            store_id=store.id,
            key_hash=hashlib.sha256(old_api_key.encode()).hexdigest(),
        )
    )

    SQLiteCredentialRecoveryRepository(database_path)
    SQLiteEmailOutboxRepository(database_path)

    return database_path, encryption_key, store.id, old_api_key


def _read_recovery_code(database_path, encryption_key):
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
    assert payload["to"] == "recovery@example.test"

    code = payload["text"].rsplit(" ", 1)[-1]
    assert len(code) == 6
    assert code.isdigit()

    return code


def test_recovery_request_does_not_reveal_whether_email_exists(
    tmp_path,
    monkeypatch,
):
    database_path, _key, _store_id, _old_key = _prepare_recovery_environment(
        tmp_path, monkeypatch
    )
    client = TestClient(app)

    known_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(uuid4()),
            "email": "recovery@example.test",
        },
    )
    unknown_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(uuid4()),
            "email": "unknown@example.test",
        },
    )

    assert known_response.status_code == 202
    assert unknown_response.status_code == 202
    assert known_response.json()["message"] == unknown_response.json()["message"]

    with closing(sqlite3.connect(database_path)) as connection:
        requests_count = connection.execute(
            "SELECT COUNT(*) FROM credential_recovery_requests"
        ).fetchone()[0]
        emails_count = connection.execute(
            "SELECT COUNT(*) FROM email_outbox"
        ).fetchone()[0]

    assert requests_count == 1
    assert emails_count == 1


def test_recovery_confirmation_replaces_old_key_and_returns_secret_once(
    tmp_path,
    monkeypatch,
):
    database_path, encryption_key, store_id, old_api_key = (
        _prepare_recovery_environment(tmp_path, monkeypatch)
    )
    client = TestClient(app)

    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(operation_id),
            "email": "recovery@example.test",
        },
    )
    assert create_response.status_code == 202

    code = _read_recovery_code(database_path, encryption_key)

    confirm_payload = {
        "operation_id": str(operation_id),
        "code": code,
    }
    confirm_response = client.post(
        "/stores/credentials/recovery/confirm",
        json=confirm_payload,
    )

    assert confirm_response.status_code == 200

    result = confirm_response.json()
    assert set(result) == {
        "credential_id",
        "store_id",
        "secret_key",
        "created_at",
    }
    assert result["store_id"] == str(store_id)

    new_api_key = result["secret_key"]
    assert isinstance(new_api_key, str)
    assert new_api_key

    new_key_hash = hashlib.sha256(new_api_key.encode()).hexdigest()

    with closing(sqlite3.connect(database_path)) as connection:
        stored_row = connection.execute(
            """
            SELECT key_hash
            FROM store_credentials
            WHERE id = ?
            """,
            (result["credential_id"],),
        ).fetchone()

    assert stored_row is not None
    assert stored_row[0] == new_key_hash
    assert stored_row[0] != new_api_key

    replay_response = client.post(
        "/stores/credentials/recovery/confirm",
        json=confirm_payload,
    )
    assert replay_response.status_code == 400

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
        active_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM store_credentials
            WHERE store_id = ? AND revoked_at IS NULL
            """,
            (str(store_id),),
        ).fetchone()[0]

    assert active_count == 1


def test_wrong_recovery_code_does_not_revoke_old_key(
    tmp_path,
    monkeypatch,
):
    _database_path, _key, _store_id, old_api_key = _prepare_recovery_environment(
        tmp_path, monkeypatch
    )
    client = TestClient(app)

    create_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(uuid4()),
            "email": "recovery@example.test",
        },
    )
    assert create_response.status_code == 202

    confirm_response = client.post(
        "/stores/credentials/recovery/confirm",
        json={
            "operation_id": create_response.json()["operation_id"],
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


def test_recovery_status_returns_pending_and_not_found(
    tmp_path,
    monkeypatch,
):
    _database_path, _key, _store_id, _old_key = _prepare_recovery_environment(
        tmp_path, monkeypatch
    )
    client = TestClient(app)

    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(operation_id),
            "email": "recovery@example.test",
        },
    )
    assert create_response.status_code == 202

    pending_response = client.post(
        "/stores/credentials/recovery/status",
        json={"operation_id": str(operation_id)},
    )
    assert pending_response.status_code == 200
    assert pending_response.json() == {"status": "pending"}

    missing_response = client.post(
        "/stores/credentials/recovery/status",
        json={"operation_id": str(uuid4())},
    )
    assert missing_response.status_code == 200
    assert missing_response.json() == {"status": "not_found"}


def test_recovery_status_returns_completed_without_credential_data(
    tmp_path,
    monkeypatch,
):
    database_path, encryption_key, _store_id, _old_key = _prepare_recovery_environment(
        tmp_path, monkeypatch
    )
    client = TestClient(app)

    operation_id = uuid4()

    create_response = client.post(
        "/stores/credentials/recovery",
        json={
            "operation_id": str(operation_id),
            "email": "recovery@example.test",
        },
    )
    assert create_response.status_code == 202

    code = _read_recovery_code(database_path, encryption_key)
    confirm_response = client.post(
        "/stores/credentials/recovery/confirm",
        json={
            "operation_id": str(operation_id),
            "code": code,
        },
    )
    assert confirm_response.status_code == 200

    status_response = client.post(
        "/stores/credentials/recovery/status",
        json={"operation_id": str(operation_id)},
    )

    assert status_response.status_code == 200
    assert status_response.json() == {"status": "completed"}
