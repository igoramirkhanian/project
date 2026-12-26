import hashlib
import stat
import uuid
from types import SimpleNamespace

import pytest

import rotate_store_key

STORE_ID = "87654321-4321-8765-4321-876543218765"
CREDENTIAL_ID = "12345678-1234-5678-1234-567812345678"
NEW_CREDENTIAL_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OPERATION_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BASE_URL = "https://example.com"


class FakeVault:
    def __init__(self, error=None):
        self.error = error
        self.saves = []
        self.credential = SimpleNamespace(
            store_id=STORE_ID,
            credential_id=CREDENTIAL_ID,
            api_key="old-secret",
            base_url=BASE_URL,
        )
        self.stores = [
            SimpleNamespace(
                store_id=STORE_ID,
                credential_id=CREDENTIAL_ID,
                base_url=BASE_URL,
            )
        ]

    def list_stores(self):
        return self.stores

    def get(self, store_id):
        if store_id != STORE_ID:
            return None
        return self.credential

    def save(self, store_id, credential_id, api_key, base_url):
        if self.error:
            raise self.error
        self.saves.append((store_id, credential_id, api_key, base_url))


def prepare_env(tmp_path, monkeypatch, content=""):
    env_file = tmp_path / ".env"
    env_file.write_text(content, encoding="utf-8")
    monkeypatch.setattr(rotate_store_key, "ENV_FILE", env_file)
    return env_file


def pending_env_content():
    return (
        f'STORE_API_BASE_URL="{BASE_URL}"\n'
        f'{rotate_store_key.PENDING_KEY}="pending-secret"\n'
        f'{rotate_store_key.OPERATION_ID}="{OPERATION_ID}"\n'
        f'{rotate_store_key.REQUESTED}="true"\n'
        f'{rotate_store_key.ROTATION_STORE_ID}="{STORE_ID}"\n'
    )


def install_pending_vault(monkeypatch):
    vault = FakeVault()
    monkeypatch.setattr(
        rotate_store_key, "EncryptedStoreCredentialVault", lambda: vault
    )
    return vault


def test_update_env_file_preserves_settings_and_sets_permissions(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        "# Existing configuration\n"
        "ADMIN_API_KEY=admin-secret\n"
        "STORE_API_KEY=old-secret\n"
        "SMTP_HOST=mail.example.com\n",
    )
    env_file.chmod(0o660)

    rotate_store_key.update_env_file(
        {
            "STORE_API_KEY": "new-secret",
            "STORE_ID": "store-id",
        }
    )

    content = env_file.read_text(encoding="utf-8")

    assert "# Existing configuration\n" in content
    assert "ADMIN_API_KEY=admin-secret\n" in content
    assert "SMTP_HOST=mail.example.com\n" in content
    assert 'STORE_API_KEY="new-secret"' in content
    assert 'STORE_ID="store-id"' in content
    assert "old-secret" not in content
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_file_removes_rotation_values_but_preserves_legacy_key(
    tmp_path, monkeypatch
):
    prepare_env(
        tmp_path,
        monkeypatch,
        "STORE_API_KEY_PENDING=legacy-pending-secret\n"
        f'{rotate_store_key.PENDING_KEY}="pending-secret"\n'
        f'{rotate_store_key.OPERATION_ID}="operation-id"\n'
        f'{rotate_store_key.REQUESTED}="true"\n'
        f'{rotate_store_key.ROTATION_STORE_ID}="{STORE_ID}"\n'
        "ADMIN_API_KEY=admin-secret\n",
    )

    rotate_store_key.update_env_file(
        {"STORE_API_KEY": "new-secret"},
        remove_keys=rotate_store_key.ROTATION_KEYS,
    )

    values = rotate_store_key.read_configuration()

    assert values["STORE_API_KEY"] == "new-secret"
    assert values["STORE_API_KEY_PENDING"] == "legacy-pending-secret"
    assert values["ADMIN_API_KEY"] == "admin-secret"
    assert rotate_store_key.PENDING_KEY not in values
    assert rotate_store_key.OPERATION_ID not in values
    assert rotate_store_key.REQUESTED not in values
    assert rotate_store_key.ROTATION_STORE_ID not in values


def test_update_env_file_creates_file_with_permissions_600(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(rotate_store_key, "ENV_FILE", env_file)

    rotate_store_key.update_env_file({"STORE_API_KEY": "new-secret"})

    assert env_file.exists()
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_file_rejects_newlines(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(rotate_store_key, "ENV_FILE", env_file)

    with pytest.raises(rotate_store_key.ClientError):
        rotate_store_key.update_env_file({"STORE_API_KEY": "secret\nINJECTED=1"})

    assert not env_file.exists()


def test_encode_env_value_escapes_quotes_and_backslashes():
    assert rotate_store_key.encode_env_value('value"with\\slashes') == (
        '"value\\"with\\\\slashes"'
    )


def test_read_configuration_uses_env_file_not_process_environment(
    tmp_path, monkeypatch
):
    prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{BASE_URL}"\n' 'STORE_API_KEY="file-secret"\n',
    )
    monkeypatch.setenv("STORE_API_KEY", "stale-process-secret")
    monkeypatch.setenv("STORE_API_BASE_URL", "https://wrong.example.com")

    values = rotate_store_key.read_configuration()

    assert values["STORE_API_KEY"] == "file-secret"
    assert values["STORE_API_BASE_URL"] == BASE_URL
    assert rotate_store_key.load_configuration() == BASE_URL


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "http://192.168.1.10:8000",
        "http://8.8.8.8",
    ],
)
def test_load_configuration_rejects_remote_http(tmp_path, monkeypatch, url):
    prepare_env(tmp_path, monkeypatch, f"STORE_API_BASE_URL={url}\n")

    with pytest.raises(rotate_store_key.ClientError, match="требуется HTTPS"):
        rotate_store_key.load_configuration()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
        "https://example.com",
    ],
)
def test_load_configuration_accepts_secure_or_local_urls(tmp_path, monkeypatch, url):
    prepare_env(tmp_path, monkeypatch, f"STORE_API_BASE_URL={url}\n")

    assert rotate_store_key.load_configuration() == url


def test_update_env_file_preserves_original_when_replace_fails(tmp_path, monkeypatch):
    env_file = prepare_env(tmp_path, monkeypatch, "ADMIN_API_KEY=admin-secret\n")

    def fail_replace(_source, _destination):
        raise OSError("simulated failure")

    monkeypatch.setattr(rotate_store_key.os, "replace", fail_replace)

    with pytest.raises(rotate_store_key.ClientError):
        rotate_store_key.update_env_file({"STORE_API_KEY": "new-secret"})

    assert env_file.read_text(encoding="utf-8") == "ADMIN_API_KEY=admin-secret\n"
    assert not list(tmp_path.glob(".env.*.tmp"))


def test_main_completes_rotation_and_saves_new_key(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{BASE_URL}"\n'
        'STORE_API_KEY="legacy-old-secret"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_ID="{CREDENTIAL_ID}"\n',
    )
    vault = install_pending_vault(monkeypatch)

    monkeypatch.setattr(
        rotate_store_key.secrets, "token_urlsafe", lambda _length: "new-secret"
    )
    monkeypatch.setattr(rotate_store_key.uuid, "uuid4", lambda: uuid.UUID(OPERATION_ID))

    answers = iter(["1", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    calls = []

    def fake_request(_base_url, endpoint, payload, expected_status, api_key=None):
        calls.append((endpoint, payload, expected_status, api_key))
        if endpoint.endswith("/confirm"):
            return {
                "credential_id": NEW_CREDENTIAL_ID,
                "store_id": STORE_ID,
                "created_at": "2026-12-21T00:00:00Z",
            }
        return {"status": "pending"}

    monkeypatch.setattr(rotate_store_key, "request_json", fake_request)

    assert rotate_store_key.main() == 0

    values = rotate_store_key.read_configuration()
    assert values["STORE_API_KEY"] == "legacy-old-secret"
    assert values["STORE_ID"] == STORE_ID
    assert values["STORE_CREDENTIAL_ID"] == CREDENTIAL_ID
    assert rotate_store_key.PENDING_KEY not in values
    assert rotate_store_key.OPERATION_ID not in values
    assert rotate_store_key.REQUESTED not in values
    assert rotate_store_key.ROTATION_STORE_ID not in values

    assert vault.saves == [(STORE_ID, NEW_CREDENTIAL_ID, "new-secret", BASE_URL)]
    assert calls[0][0] == "/stores/credentials/rotation"
    assert calls[0][1]["new_key_hash"] == hashlib.sha256(b"new-secret").hexdigest()
    assert calls[0][3] == "old-secret"
    assert calls[1][0] == "/stores/credentials/rotation/confirm"
    assert calls[1][1]["code"] == "123456"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_main_preserves_rotation_data_when_confirmation_fails(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{BASE_URL}"\n'
        'STORE_API_KEY="legacy-old-secret"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_ID="{CREDENTIAL_ID}"\n',
    )
    vault = install_pending_vault(monkeypatch)

    monkeypatch.setattr(
        rotate_store_key.secrets, "token_urlsafe", lambda _length: "pending-secret"
    )
    monkeypatch.setattr(rotate_store_key.uuid, "uuid4", lambda: uuid.UUID(OPERATION_ID))
    answers = iter(["1", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    def fake_request(_base_url, endpoint, _payload, _expected_status, api_key=None):
        if endpoint.endswith("/confirm"):
            raise rotate_store_key.ClientError("Тестовая ошибка подтверждения.")
        assert api_key == "old-secret"
        return {"status": "pending"}

    monkeypatch.setattr(rotate_store_key, "request_json", fake_request)

    assert rotate_store_key.main() == 1

    values = rotate_store_key.read_configuration()
    assert values["STORE_API_KEY"] == "legacy-old-secret"
    assert values[rotate_store_key.PENDING_KEY] == "pending-secret"
    assert values[rotate_store_key.OPERATION_ID] == OPERATION_ID
    assert values[rotate_store_key.REQUESTED] == "true"
    assert values[rotate_store_key.ROTATION_STORE_ID] == STORE_ID
    assert vault.saves == []
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_main_recovers_completed_rotation_without_confirmation_code(
    tmp_path, monkeypatch
):
    prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{BASE_URL}"\n'
        'STORE_API_KEY_PENDING="legacy-pending-secret"\n'
        'STORE_API_KEY="legacy-old-secret"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_ID="{CREDENTIAL_ID}"\n' + pending_env_content(),
    )
    vault = install_pending_vault(monkeypatch)
    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status, api_key=None):
        calls.append(endpoint)
        assert endpoint == "/stores/credentials/rotation/status"
        assert payload["new_key_hash"] == hashlib.sha256(b"pending-secret").hexdigest()
        assert api_key is None
        return {
            "status": "completed",
            "credential_id": NEW_CREDENTIAL_ID,
            "store_id": STORE_ID,
            "created_at": "2026-12-21T00:00:00Z",
        }

    monkeypatch.setattr(rotate_store_key, "request_json", fake_request)

    assert rotate_store_key.main() == 0

    values = rotate_store_key.read_configuration()
    assert values["STORE_API_KEY"] == "legacy-old-secret"
    assert values["STORE_API_KEY_PENDING"] == "legacy-pending-secret"
    assert values["STORE_CREDENTIAL_ID"] == CREDENTIAL_ID
    assert values["STORE_ID"] == STORE_ID
    assert rotate_store_key.PENDING_KEY not in values
    assert rotate_store_key.OPERATION_ID not in values
    assert rotate_store_key.REQUESTED not in values
    assert rotate_store_key.ROTATION_STORE_ID not in values
    assert vault.saves == [(STORE_ID, NEW_CREDENTIAL_ID, "pending-secret", BASE_URL)]
    assert calls == ["/stores/credentials/rotation/status"]


def test_main_declines_new_operation_for_locked_rotation(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        pending_env_content(),
    )
    vault = install_pending_vault(monkeypatch)
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")

    def fake_request(_base_url, endpoint, _payload, _expected_status, api_key=None):
        assert endpoint == "/stores/credentials/rotation/status"
        return {"status": "locked"}

    monkeypatch.setattr(rotate_store_key, "request_json", fake_request)

    assert rotate_store_key.main() == 1

    values = rotate_store_key.read_configuration()
    assert values[rotate_store_key.PENDING_KEY] == "pending-secret"
    assert values[rotate_store_key.OPERATION_ID] == OPERATION_ID
    assert values[rotate_store_key.REQUESTED] == "true"
    assert values[rotate_store_key.ROTATION_STORE_ID] == STORE_ID
    assert vault.saves == []
    assert env_file.read_text(encoding="utf-8") == pending_env_content()


def test_main_preserves_rotation_data_when_status_request_fails(tmp_path, monkeypatch):
    env_file = prepare_env(tmp_path, monkeypatch, pending_env_content())
    install_pending_vault(monkeypatch)
    original = env_file.read_text(encoding="utf-8")

    def fail_request(*_args, **_kwargs):
        raise rotate_store_key.ClientError("Тестовая ошибка сети.")

    monkeypatch.setattr(rotate_store_key, "request_json", fail_request)

    assert rotate_store_key.main() == 1
    assert env_file.read_text(encoding="utf-8") == original


def test_main_preserves_rotation_data_when_not_found_retry_is_rejected(
    tmp_path, monkeypatch
):
    env_file = prepare_env(tmp_path, monkeypatch, pending_env_content())
    install_pending_vault(monkeypatch)
    original = env_file.read_text(encoding="utf-8")
    calls = []

    def fake_request(_base_url, endpoint, payload, expected_status, api_key=None):
        calls.append(endpoint)

        if endpoint.endswith("/status"):
            assert payload["operation_id"] == OPERATION_ID
            assert (
                payload["new_key_hash"] == hashlib.sha256(b"pending-secret").hexdigest()
            )
            return {"status": "not_found"}

        assert endpoint == "/stores/credentials/rotation"
        assert payload["operation_id"] == OPERATION_ID
        assert payload["new_key_hash"] == hashlib.sha256(b"pending-secret").hexdigest()
        assert expected_status == 202
        assert api_key == "old-secret"
        raise rotate_store_key.ClientError("Операция отклонена сервером.")

    monkeypatch.setattr(rotate_store_key, "request_json", fake_request)

    assert rotate_store_key.main() == 1
    assert calls == [
        "/stores/credentials/rotation/status",
        "/stores/credentials/rotation",
    ]
    assert env_file.read_text(encoding="utf-8") == original


def test_sync_directory_calls_fsync_and_closes_descriptor(tmp_path, monkeypatch):
    calls: list[tuple[str, object, object | None]] = []

    def fake_open(path: str, flags: int) -> int:
        calls.append(("open", path, flags))
        return 42

    def fake_fsync(descriptor: int) -> None:
        calls.append(("fsync", descriptor, None))

    def fake_close(descriptor: int) -> None:
        calls.append(("close", descriptor, None))

    monkeypatch.setattr(rotate_store_key.os, "open", fake_open)
    monkeypatch.setattr(rotate_store_key.os, "fsync", fake_fsync)
    monkeypatch.setattr(rotate_store_key.os, "close", fake_close)

    assert rotate_store_key._sync_directory(tmp_path) is True
    assert calls[0][0] == "open"
    assert calls[0][1] == str(tmp_path)
    assert calls[1] == ("fsync", 42, None)
    assert calls[2] == ("close", 42, None)


def test_sync_directory_returns_false_when_fsync_fails(tmp_path, monkeypatch):
    closed = []

    monkeypatch.setattr(rotate_store_key.os, "open", lambda _path, _flags: 42)

    def fail_fsync(_descriptor):
        raise OSError("simulated fsync failure")

    monkeypatch.setattr(rotate_store_key.os, "fsync", fail_fsync)
    monkeypatch.setattr(
        rotate_store_key.os,
        "close",
        lambda descriptor: closed.append(descriptor),
    )

    assert rotate_store_key._sync_directory(tmp_path) is False
    assert closed == [42]


def test_update_env_file_warns_when_directory_sync_is_unsupported(
    tmp_path, monkeypatch, capsys
):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(rotate_store_key, "ENV_FILE", env_file)
    monkeypatch.setattr(rotate_store_key, "_sync_directory", lambda _directory: False)

    rotate_store_key.update_env_file({"STORE_API_KEY": "test-key"})

    assert 'STORE_API_KEY="test-key"' in env_file.read_text(encoding="utf-8")
    assert "Предупреждение" in capsys.readouterr().err
