import stat
import uuid
from types import SimpleNamespace

import pytest

import recover_store_credential as recovery

STORE_ID = "87654321-4321-8765-4321-876543218765"
OLD_CREDENTIAL_ID = "12345678-1234-5678-1234-567812345678"
NEW_CREDENTIAL_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OTHER_STORE_ID = "bbbbbbbb-1111-4111-8111-bbbbbbbbbbbb"
OPERATION_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
NEW_SECRET = "server-generated-secret"


class FakeVault:
    def __init__(self, error=None):
        self.error = error
        self.saves = []

    def save(self, *, store_id, credential_id, api_key, base_url):
        if self.error:
            raise self.error
        self.saves.append((store_id, credential_id, api_key, base_url))


def install_fake_vault(monkeypatch):
    vault = FakeVault()
    monkeypatch.setattr(
        recovery,
        "EncryptedStoreCredentialVault",
        lambda: vault,
    )
    return vault


def prepare_env(tmp_path, monkeypatch, content=""):
    env_file = tmp_path / ".env"
    env_file.write_text(content, encoding="utf-8")
    monkeypatch.setattr(recovery, "ENV_FILE", env_file)
    install_fake_vault(monkeypatch)

    monkeypatch.setattr(
        recovery.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=0),
    )

    return env_file


def completed_response():
    return {
        "credential_id": NEW_CREDENTIAL_ID,
        "store_id": STORE_ID,
        "secret_key": NEW_SECRET,
        "created_at": "2026-12-21T00:00:00Z",
    }


def patch_operation_id(monkeypatch):
    monkeypatch.setattr(
        recovery.uuid,
        "uuid4",
        lambda: uuid.UUID(OPERATION_ID),
    )


def test_main_completes_recovery_and_saves_server_key(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        'STORE_API_KEY="old-secret"\n'
        f'STORE_ID="{OTHER_STORE_ID}"\n'
        f'STORE_CREDENTIAL_ID="{OLD_CREDENTIAL_ID}"\n',
    )
    vault = install_fake_vault(monkeypatch)
    patch_operation_id(monkeypatch)

    answers = iter(["owner@example.com", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    worker_calls = []

    def fake_worker(*args, **kwargs):
        worker_calls.append((args, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(recovery.subprocess, "run", fake_worker)

    calls = []

    def fake_request(base_url, endpoint, payload, expected_status):
        calls.append((base_url, endpoint, payload, expected_status))

        if endpoint.endswith("/confirm"):
            return completed_response()

        return {
            "operation_id": OPERATION_ID,
            "message": "Если магазин существует, код будет отправлен.",
        }

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 0

    values = recovery.read_configuration()

    assert vault.saves == [
        (STORE_ID, NEW_CREDENTIAL_ID, NEW_SECRET, "https://example.com")
    ]
    assert values["STORE_API_KEY"] == "old-secret"
    assert values["STORE_ID"] == OTHER_STORE_ID
    assert values["STORE_CREDENTIAL_ID"] == OLD_CREDENTIAL_ID

    assert recovery.OPERATION_ID not in values
    assert recovery.REQUESTED not in values
    assert recovery.RECOVERY_KEYS.isdisjoint(values)

    assert len(worker_calls) == 1
    assert worker_calls[0][0][0] == [
        recovery.sys.executable,
        str(recovery.PROJECT_DIR / "run_email_worker.py"),
    ]
    assert worker_calls[0][1]["cwd"] == recovery.PROJECT_DIR
    assert worker_calls[0][1]["check"] is True

    assert len(calls) == 2

    assert calls[0][1] == "/stores/credentials/recovery"
    assert calls[0][2] == {
        "operation_id": OPERATION_ID,
        "email": "owner@example.com",
    }
    assert "new_key_hash" not in calls[0][2]
    assert calls[0][3] == 202

    assert calls[1][1] == "/stores/credentials/recovery/confirm"
    assert calls[1][2] == {
        "operation_id": OPERATION_ID,
        "code": "123456",
    }
    assert calls[1][3] == 200

    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_main_preserves_pending_recovery_when_vault_save_fails(
    tmp_path, monkeypatch, capsys
):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n',
    )
    patch_operation_id(monkeypatch)

    vault = FakeVault(error=OSError("simulated vault failure"))
    monkeypatch.setattr(
        recovery,
        "EncryptedStoreCredentialVault",
        lambda: vault,
    )

    answers = iter(["owner@example.com", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    monkeypatch.setattr(
        recovery.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=0),
    )

    def fake_request(_base_url, endpoint, _payload, _expected_status):
        if endpoint.endswith("/confirm"):
            return completed_response()

        return {
            "operation_id": OPERATION_ID,
            "message": "Если магазин существует, код будет отправлен.",
        }

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 1

    values = recovery.read_configuration()
    output = capsys.readouterr().out

    assert values[recovery.OPERATION_ID] == OPERATION_ID
    assert values[recovery.REQUESTED] == "true"
    assert NEW_SECRET not in output
    assert "Восстановление подтверждено." not in output
    assert "не удалось сохранить" in output.lower()
    assert vault.saves == []


def test_main_resumes_pending_recovery_without_new_request(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n',
    )

    vault = install_fake_vault(monkeypatch)
    monkeypatch.setattr("builtins.input", lambda _prompt: "123456")

    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status):
        calls.append((endpoint, payload))

        if endpoint.endswith("/status"):
            return {"status": "pending"}

        return completed_response()

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 0

    assert [call[0] for call in calls] == [
        "/stores/credentials/recovery/status",
        "/stores/credentials/recovery/confirm",
    ]

    assert calls[0][1] == {"operation_id": OPERATION_ID}
    assert calls[1][1] == {
        "operation_id": OPERATION_ID,
        "code": "123456",
    }

    values = recovery.read_configuration()
    assert vault.saves == [
        (STORE_ID, NEW_CREDENTIAL_ID, NEW_SECRET, "https://example.com")
    ]
    assert "STORE_API_KEY" not in values
    assert recovery.OPERATION_ID not in values
    assert recovery.REQUESTED not in values


def test_main_does_not_retrieve_secret_for_completed_operation(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        'STORE_API_KEY="old-secret"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_ID="{OLD_CREDENTIAL_ID}"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n',
    )
    original = env_file.read_text(encoding="utf-8")

    monkeypatch.setattr("builtins.input", lambda _prompt: "n")

    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status):
        calls.append(endpoint)
        return {"status": "completed"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 1

    assert calls == ["/stores/credentials/recovery/status"]
    assert env_file.read_text(encoding="utf-8") == original


def test_main_starts_new_operation_after_completed_status(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        f'STORE_ID="{STORE_ID}"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n',
    )

    patch_operation_id(monkeypatch)

    answers = iter(["y", "owner@example.com", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status):
        calls.append((endpoint, payload))

        if endpoint.endswith("/status"):
            return {"status": "completed"}

        if endpoint.endswith("/confirm"):
            return completed_response()

        return {"message": "accepted"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 0

    assert [call[0] for call in calls] == [
        "/stores/credentials/recovery/status",
        "/stores/credentials/recovery",
        "/stores/credentials/recovery/confirm",
    ]

    assert calls[1][1] == {
        "operation_id": OPERATION_ID,
        "email": "owner@example.com",
    }


@pytest.mark.parametrize("status", ["expired", "locked", "not_found"])
def test_main_can_start_new_operation_after_terminal_status(
    tmp_path, monkeypatch, status
):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n',
    )

    patch_operation_id(monkeypatch)

    answers = iter(["y", "owner@example.com", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status):
        calls.append(endpoint)

        if endpoint.endswith("/status"):
            return {"status": status}

        if endpoint.endswith("/confirm"):
            return completed_response()

        return {"message": "accepted"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 0

    assert calls == [
        "/stores/credentials/recovery/status",
        "/stores/credentials/recovery",
        "/stores/credentials/recovery/confirm",
    ]


def test_main_preserves_operation_when_confirmation_fails(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n' 'STORE_API_KEY="old-secret"\n',
    )
    patch_operation_id(monkeypatch)

    answers = iter(["owner@example.com", "123456"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    def fake_request(_base_url, endpoint, _payload, _expected_status):
        if endpoint.endswith("/confirm"):
            raise recovery.ClientError("Тестовая ошибка.")

        return {"message": "accepted"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 1

    values = recovery.read_configuration()

    assert values["STORE_API_KEY"] == "old-secret"
    assert values[recovery.OPERATION_ID] == OPERATION_ID
    assert values[recovery.REQUESTED] == "true"
    assert "STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING" not in values


def test_main_preserves_operation_when_status_request_fails(tmp_path, monkeypatch):
    content = (
        'STORE_API_BASE_URL="https://example.com"\n'
        'STORE_API_KEY="old-secret"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n'
    )
    env_file = prepare_env(tmp_path, monkeypatch, content)

    def fail_request(*_args, **_kwargs):
        raise recovery.ClientError("Ошибка сети.")

    monkeypatch.setattr(recovery, "request_json", fail_request)

    assert recovery.main() == 1
    assert env_file.read_text(encoding="utf-8") == content


def test_main_preserves_operation_when_email_worker_fails(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n',
    )
    patch_operation_id(monkeypatch)

    monkeypatch.setattr(
        "builtins.input",
        lambda _prompt: "owner@example.com",
    )

    calls = []

    def fake_request(_base_url, endpoint, payload, _expected_status):
        calls.append(endpoint)
        return {"message": "accepted"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    def fail_worker(*_args, **_kwargs):
        raise recovery.subprocess.CalledProcessError(1, "worker")

    monkeypatch.setattr(recovery.subprocess, "run", fail_worker)

    assert recovery.main() == 1

    values = recovery.read_configuration()
    assert values[recovery.OPERATION_ID] == OPERATION_ID
    assert values[recovery.REQUESTED] == "true"
    assert calls == ["/stores/credentials/recovery"]


def test_main_rejects_invalid_confirmation_code(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n',
    )
    patch_operation_id(monkeypatch)

    answers = iter(["owner@example.com", "12345"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    calls = []

    def fake_request(_base_url, endpoint, _payload, _expected_status):
        calls.append(endpoint)
        return {"message": "accepted"}

    monkeypatch.setattr(recovery, "request_json", fake_request)

    assert recovery.main() == 1
    assert calls == ["/stores/credentials/recovery"]


def test_validate_response_rejects_invalid_ids():
    with pytest.raises(recovery.ClientError):
        recovery.validate_response(
            {
                "credential_id": "invalid",
                "store_id": STORE_ID,
                "secret_key": NEW_SECRET,
            }
        )


def test_validate_response_rejects_missing_secret():
    with pytest.raises(recovery.ClientError, match="новый API Key"):
        recovery.validate_response(
            {
                "credential_id": NEW_CREDENTIAL_ID,
                "store_id": STORE_ID,
            }
        )


def test_validate_response_accepts_server_store_id():
    assert recovery.validate_response(
        {
            "credential_id": NEW_CREDENTIAL_ID,
            "store_id": OTHER_STORE_ID,
            "secret_key": NEW_SECRET,
        }
    ) == (NEW_CREDENTIAL_ID, OTHER_STORE_ID, NEW_SECRET)


def test_update_env_file_removes_recovery_values(tmp_path, monkeypatch):
    env_file = prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING="legacy-secret"\n'
        f'STORE_CREDENTIAL_RECOVERY_OPERATION_ID="{OPERATION_ID}"\n'
        'STORE_CREDENTIAL_RECOVERY_REQUESTED="true"\n'
        'ADMIN_API_KEY="admin-secret"\n',
    )

    recovery.update_env_file({}, remove_keys=recovery.RECOVERY_KEYS)

    content = env_file.read_text(encoding="utf-8")

    assert "legacy-secret" not in content
    assert OPERATION_ID not in content
    assert recovery.REQUESTED not in content
    assert "ADMIN_API_KEY" in content
    assert "STORE_API_KEY=" not in content


def test_update_env_file_rejects_newlines(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(recovery, "ENV_FILE", env_file)

    with pytest.raises(recovery.ClientError):
        recovery.update_env_file({"STORE_API_KEY": "secret\nINJECTED=1"})

    assert not env_file.exists()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "http://192.168.1.10:8000",
        "http://8.8.8.8",
    ],
)
def test_load_configuration_rejects_remote_http(tmp_path, monkeypatch, url):
    prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{url}"\n',
    )

    with pytest.raises(
        recovery.ClientError,
        match="требуется HTTPS",
    ):
        recovery.load_configuration()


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
    prepare_env(
        tmp_path,
        monkeypatch,
        f'STORE_API_BASE_URL="{url}"\n',
    )

    assert recovery.load_configuration() == url


def test_create_new_operation_removes_legacy_pending_secret(tmp_path, monkeypatch):
    prepare_env(
        tmp_path,
        monkeypatch,
        'STORE_API_BASE_URL="https://example.com"\n'
        'STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING="obsolete-secret"\n',
    )
    patch_operation_id(monkeypatch)

    operation_id = recovery.create_new_operation()

    values = recovery.read_configuration()

    assert operation_id == OPERATION_ID
    assert values[recovery.OPERATION_ID] == OPERATION_ID
    assert values[recovery.REQUESTED] == "false"
    assert "STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING" not in values
