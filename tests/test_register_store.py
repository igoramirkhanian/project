import stat

import pytest

import register_store


@pytest.fixture(autouse=True)
def isolate_store_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("STORE_API_KEY", raising=False)
    monkeypatch.setattr(register_store, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(
        register_store.subprocess,
        "run",
        lambda *args, **kwargs: None,
    )


def test_update_env_file_preserves_existing_settings_and_comments(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Existing configuration\n"
        "ADMIN_API_KEY=admin-secret\n"
        "SMTP_HOST=mail.example.com\n"
        "\n"
        "PURCHASES_DATABASE_PATH=/data/purchases.db\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    register_store.update_env_file(
        {
            "STORE_API_BASE_URL": "http://127.0.0.1:8000",
            "STORE_API_KEY": "new-store-secret",
            "STORE_ID": "store-id",
            "STORE_CREDENTIAL_ID": "credential-id",
        }
    )

    content = env_file.read_text(encoding="utf-8")

    assert "# Existing configuration\n" in content
    assert "ADMIN_API_KEY=admin-secret\n" in content
    assert "SMTP_HOST=mail.example.com\n" in content
    assert "PURCHASES_DATABASE_PATH=/data/purchases.db\n" in content
    assert 'STORE_API_BASE_URL="http://127.0.0.1:8000"\n' in content
    assert 'STORE_API_KEY="new-store-secret"\n' in content
    assert 'STORE_ID="store-id"\n' in content
    assert 'STORE_CREDENTIAL_ID="credential-id"\n' in content
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_file_restricts_existing_insecure_permissions(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ADMIN_API_KEY=admin-secret\\n", encoding="utf-8")
    env_file.chmod(0o644)
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    register_store.update_env_file({"STORE_API_KEY": "new-secret"})

    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_file_replaces_existing_store_settings(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "STORE_API_KEY=old-secret\n"
        "ADMIN_API_KEY=admin-secret\n"
        "STORE_API_KEY=duplicate-old-secret\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    register_store.update_env_file({"STORE_API_KEY": "new-secret"})

    content = env_file.read_text(encoding="utf-8")

    assert content.count('STORE_API_KEY="new-secret"') == 2
    assert "old-secret" not in content
    assert "duplicate-old-secret" not in content
    assert "ADMIN_API_KEY=admin-secret" in content


def test_update_env_file_creates_file_with_restricted_permissions(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    register_store.update_env_file({"STORE_API_KEY": "new-secret"})

    assert env_file.exists()
    assert 'STORE_API_KEY="new-secret"' in env_file.read_text(encoding="utf-8")
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_file_rejects_newlines_in_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    with pytest.raises(register_store.ClientError):
        register_store.update_env_file({"STORE_API_KEY": "secret\nINJECTED=1"})

    assert not env_file.exists()


def test_validate_credential_returns_identifiers_and_secret():
    data = {
        "credential_id": "12345678-1234-5678-1234-567812345678",
        "store_id": "87654321-4321-8765-4321-876543218765",
        "secret_key": "one-time-secret",
        "created_at": "2026-12-20T12:00:00Z",
    }

    result = register_store.validate_credential(data)

    assert result == (
        "12345678-1234-5678-1234-567812345678",
        "87654321-4321-8765-4321-876543218765",
        "one-time-secret",
    )


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"credential_id": "invalid"},
        {
            "credential_id": "12345678-1234-5678-1234-567812345678",
            "store_id": "87654321-4321-8765-4321-876543218765",
            "secret_key": "",
            "created_at": "2026-12-20T12:00:00Z",
        },
    ],
)
def test_validate_credential_rejects_invalid_data(data):
    with pytest.raises(register_store.ClientError):
        register_store.validate_credential(data)


def test_encode_env_value_escapes_quotes_and_backslashes():
    assert register_store.encode_env_value('value"with\\slashes') == (
        '"value\\"with\\\\slashes"'
    )


def test_update_env_file_reports_atomic_write_failure(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ADMIN_API_KEY=admin-secret\n", encoding="utf-8")
    monkeypatch.setattr(register_store, "ENV_FILE", env_file)

    def fail_replace(_source, _destination):
        raise OSError("simulated failure")

    monkeypatch.setattr(register_store.os, "replace", fail_replace)

    with pytest.raises(register_store.ClientError):
        register_store.update_env_file({"STORE_API_KEY": "new-secret"})

    assert env_file.read_text(encoding="utf-8") == ("ADMIN_API_KEY=admin-secret\n")
    assert not list(tmp_path.glob(".env.*.tmp"))


def test_load_configuration_uses_default_url(monkeypatch):
    monkeypatch.delenv("STORE_API_BASE_URL", raising=False)
    monkeypatch.setattr(register_store, "ENV_FILE", None)

    assert register_store.load_configuration() == register_store.DEFAULT_API_URL


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com",
        "http://",
        "http://user:password@example.com",
        "http://example.com?token=secret",
        "http://example.com#fragment",
        "http://[invalid",
    ],
)
def test_load_configuration_rejects_invalid_urls(monkeypatch, url):
    monkeypatch.setenv("STORE_API_BASE_URL", url)
    monkeypatch.setattr(register_store, "ENV_FILE", None)

    with pytest.raises(register_store.ClientError):
        register_store.load_configuration()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "http://192.168.1.10:8000",
        "http://8.8.8.8",
    ],
)
def test_load_configuration_rejects_remote_http(monkeypatch, url):
    monkeypatch.setenv("STORE_API_BASE_URL", url)
    monkeypatch.setattr(register_store, "ENV_FILE", None)

    with pytest.raises(register_store.ClientError, match="требуется HTTPS"):
        register_store.load_configuration()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
        "https://example.com",
    ],
)
def test_load_configuration_accepts_secure_or_local_urls(monkeypatch, url):
    monkeypatch.setenv("STORE_API_BASE_URL", url)
    monkeypatch.setattr(register_store, "ENV_FILE", None)

    assert register_store.load_configuration() == url


def test_load_configuration_removes_trailing_slashes(monkeypatch):
    monkeypatch.setenv(
        "STORE_API_BASE_URL",
        "https://example.com///",
    )
    monkeypatch.setattr(register_store, "ENV_FILE", None)

    assert register_store.load_configuration() == "https://example.com"


def test_request_json_sends_post_json_and_returns_response(monkeypatch):
    class FakeResponse:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"accepted": true}'

    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(register_store, "open_without_redirects", fake_urlopen)

    result = register_store.request_json(
        "http://127.0.0.1:8000",
        "/stores/registration",
        {"name": "Shop", "email": "shop@example.com"},
        202,
    )

    assert result == {"accepted": True}
    assert captured["request"].method == "POST"
    assert captured["request"].full_url == ("http://127.0.0.1:8000/stores/registration")
    assert captured["request"].get_header("Content-type") == "application/json"
    assert captured["timeout"] == register_store.TIMEOUT


def test_request_json_rejects_unexpected_status(monkeypatch):
    class FakeResponse:
        status = 500

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    monkeypatch.setattr(
        register_store,
        "open_without_redirects",
        lambda *args, **_kwargs: FakeResponse(),
    )

    with pytest.raises(register_store.ClientError):
        register_store.request_json(
            "http://example.com",
            "/stores/registration",
            {},
            202,
        )


def test_request_json_handles_registration_connection_error(monkeypatch):
    from urllib.error import URLError

    def fail_request(*args, **_kwargs):
        raise URLError("connection failed")

    monkeypatch.setattr(register_store, "open_without_redirects", fail_request)

    with pytest.raises(register_store.ClientError, match="связаться"):
        register_store.request_json(
            "http://example.com",
            "/stores/registration",
            {},
            202,
        )


def test_request_json_marks_confirmation_result_as_unknown(monkeypatch):
    from urllib.error import URLError

    def fail_request(*args, **_kwargs):
        raise URLError("connection failed")

    monkeypatch.setattr(register_store, "open_without_redirects", fail_request)

    with pytest.raises(
        register_store.ClientError,
        match="Результат операции неизвестен",
    ):
        register_store.request_json(
            "http://example.com",
            "/stores/registration/confirm",
            {"email": "shop@example.com", "code": "123456"},
            200,
        )


def test_request_json_handles_invalid_json(monkeypatch):
    class FakeResponse:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"not-json"

    monkeypatch.setattr(
        register_store,
        "open_without_redirects",
        lambda *args, **_kwargs: FakeResponse(),
    )

    with pytest.raises(register_store.ClientError, match="некорректный ответ"):
        register_store.request_json(
            "http://example.com",
            "/stores/registration",
            {},
            202,
        )


def test_request_json_reports_existing_registration_email(monkeypatch):
    from email.message import Message
    from io import BytesIO
    from urllib.error import HTTPError

    def raise_http_error(*args, **_kwargs):
        raise HTTPError(
            url="http://localhost/stores/registration",
            code=409,
            msg="Conflict",
            hdrs=Message(),
            fp=BytesIO(b'{"detail":"Email is already in use"}'),
        )

    monkeypatch.setattr(register_store, "open_without_redirects", raise_http_error)

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.request_json(
            "http://localhost",
            "/stores/registration",
            {"name": "Test", "email": "test@example.com"},
            202,
        )

    assert str(exc_info.value) == ("Этот email уже используется. Укажите другой email.")


def test_request_json_handles_registration_http_error(monkeypatch):
    from email.message import Message
    from io import BytesIO
    from urllib.error import HTTPError

    def raise_http_error(*args, **_kwargs):
        raise HTTPError(
            url="http://localhost/stores/registration",
            code=503,
            msg="Service Unavailable",
            hdrs=Message(),
            fp=BytesIO(b"internal-secret-response"),
        )

    monkeypatch.setattr(register_store, "open_without_redirects", raise_http_error)

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.request_json(
            "http://localhost",
            "/stores/registration",
            {"name": "Test", "email": "test@example.com"},
            202,
        )

    assert str(exc_info.value) == "Ошибка запроса регистрации: HTTP 503."
    assert "internal-secret-response" not in str(exc_info.value)


def test_request_json_handles_invalid_confirmation_code(monkeypatch):
    from email.message import Message
    from io import BytesIO
    from urllib.error import HTTPError

    def raise_http_error(*args, **_kwargs):
        raise HTTPError(
            url="http://localhost/stores/registration/confirm",
            code=400,
            msg="Bad Request",
            hdrs=Message(),
            fp=BytesIO(b"internal-secret-response"),
        )

    monkeypatch.setattr(register_store, "open_without_redirects", raise_http_error)

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.request_json(
            "http://localhost",
            "/stores/registration/confirm",
            {"email": "test@example.com", "code": "123456"},
            200,
        )

    assert str(exc_info.value) == ("Код неверный, просрочен или заявка недоступна.")
    assert "internal-secret-response" not in str(exc_info.value)


def test_request_json_handles_confirmation_server_error(monkeypatch):
    from email.message import Message
    from io import BytesIO
    from urllib.error import HTTPError

    def raise_http_error(*args, **_kwargs):
        raise HTTPError(
            url="http://localhost/stores/registration/confirm",
            code=500,
            msg="Internal Server Error",
            hdrs=Message(),
            fp=BytesIO(b"internal-secret-response"),
        )

    monkeypatch.setattr(register_store, "open_without_redirects", raise_http_error)

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.request_json(
            "http://localhost",
            "/stores/registration/confirm",
            {"email": "test@example.com", "code": "123456"},
            200,
        )

    assert str(exc_info.value) == "Ошибка подтверждения: HTTP 500."
    assert "internal-secret-response" not in str(exc_info.value)


def test_main_success_saves_and_prints_api_key(monkeypatch, capsys):
    inputs = iter(["Test Store", "owner@example.com", "+995555000000", "123456"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    credential = {
        "credential_id": "11111111-1111-4111-8111-111111111111",
        "store_id": "22222222-2222-4222-8222-222222222222",
        "secret_key": "test-secret-key",
        "created_at": "2026-12-20T12:00:00Z",
    }
    calls = []

    def fake_request_json(base_url, endpoint, payload, expected_status):
        calls.append((base_url, endpoint, payload, expected_status))
        if endpoint == "/stores/registration":
            return {
                "message": "accepted",
                "request_id": "33333333-3333-4333-8333-333333333333",
            }
        if endpoint == "/stores/registration/confirm":
            return credential
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    saved_credentials = {}

    class FakeVault:
        def save(self, **values):
            saved_credentials.update(values)

    saved_env = {}

    monkeypatch.setattr(register_store, "request_json", fake_request_json)
    monkeypatch.setattr(register_store, "EncryptedStoreCredentialVault", FakeVault)
    monkeypatch.setattr(
        register_store, "update_env_file", lambda values: saved_env.update(values)
    )

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 0
    assert "test-secret-key" in output
    assert "API Key" in output
    assert saved_credentials == {
        "store_id": credential["store_id"],
        "credential_id": credential["credential_id"],
        "api_key": "test-secret-key",
        "base_url": "http://localhost:8000",
    }
    assert saved_env == {
        "STORE_API_BASE_URL": "http://localhost:8000",
        "STORE_REGISTRATION_REQUEST_ID": "",
    }
    assert [call[1] for call in calls] == [
        "/stores/registration",
        "/stores/registration/confirm",
    ]


def test_main_reports_vault_save_failure_without_printing_key(monkeypatch, capsys):
    inputs = iter(["Test Store", "owner@example.com", "", "123456"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    credential = {
        "credential_id": "11111111-1111-4111-8111-111111111111",
        "store_id": "22222222-2222-4222-8222-222222222222",
        "secret_key": "fallback-secret-key",
        "created_at": "2026-12-20T12:00:00Z",
    }

    def fake_request_json(base_url, endpoint, payload, expected_status):
        if endpoint == "/stores/registration":
            return {
                "message": "accepted",
                "request_id": "33333333-3333-4333-8333-333333333333",
            }
        return credential

    class FailingVault:
        def save(self, **_values):
            raise OSError("simulated vault failure")

    monkeypatch.setattr(register_store, "request_json", fake_request_json)
    monkeypatch.setattr(register_store, "EncryptedStoreCredentialVault", FailingVault)

    monkeypatch.setattr(register_store, "update_env_file", lambda _values: None)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert "fallback-secret-key" not in output
    assert "защищённое хранилище не удалось" in output
    assert "Не запускайте регистрацию повторно." in output


def test_main_does_not_repeat_registration_after_unknown_confirmation_result(
    monkeypatch, capsys
):
    inputs = iter(
        [
            "Test Store",
            "owner@example.com",
            "",
            "123456",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    calls = []

    def fake_request_json(base_url, endpoint, payload, expected_status):
        calls.append(endpoint)

        if endpoint == "/stores/registration":
            return {
                "message": "accepted",
                "request_id": "33333333-3333-4333-8333-333333333333",
            }

        raise register_store.ClientError(
            "Не удалось получить ответ при подтверждении. "
            "Результат операции неизвестен. Не запускайте регистрацию повторно."
        )

    monkeypatch.setattr(register_store, "request_json", fake_request_json)

    result = register_store.main()

    output = capsys.readouterr().out

    assert result == 1
    assert calls == [
        "/stores/registration",
        "/stores/registration/confirm",
    ]
    assert "Результат операции неизвестен" in output
    assert "Не запускайте регистрацию повторно" in output


def test_load_configuration_wraps_dotenv_error(monkeypatch):
    def fail_loading(*args, **_kwargs):
        raise OSError("private filesystem details")

    monkeypatch.setattr("dotenv.load_dotenv", fail_loading)

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.load_configuration()

    assert str(exc_info.value) == "Не удалось прочитать настройки окружения."
    assert "private filesystem details" not in str(exc_info.value)


def test_validate_credential_rejects_empty_created_at():
    credential = {
        "credential_id": "11111111-1111-4111-8111-111111111111",
        "store_id": "22222222-2222-4222-8222-222222222222",
        "secret_key": "test-secret",
        "created_at": "",
    }

    with pytest.raises(register_store.ClientError) as exc_info:
        register_store.validate_credential(credential)

    assert str(exc_info.value) == "Ответ сервера неполный."


@pytest.mark.parametrize(
    ("name", "email", "expected_message"),
    [
        ("", "owner@example.com", "Название магазина и email обязательны."),
        ("Test Store", "", "Название магазина и email обязательны."),
        ("Test Store", "invalid-email", "Проверьте правильность email."),
        (
            "Test Store",
            "a" * 245 + "@example.com",
            "Проверьте правильность email.",
        ),
    ],
)
def test_main_rejects_invalid_registration_input(
    monkeypatch, capsys, name, email, expected_message
):
    inputs = iter([name, email, ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    calls = []

    def fake_request_json(*args, **_kwargs):
        calls.append(args)
        return {
            "message": "accepted",
            "request_id": "33333333-3333-4333-8333-333333333333",
        }

    monkeypatch.setattr(register_store, "request_json", fake_request_json)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert expected_message in output
    assert calls == []


def test_main_rejects_invalid_confirmation_code(monkeypatch, capsys):
    inputs = iter(
        [
            "Test Store",
            "owner@example.com",
            "",
            "123",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    calls = []

    def fake_request_json(base_url, endpoint, payload, expected_status):
        calls.append(endpoint)
        return {
            "message": "accepted",
            "request_id": "33333333-3333-4333-8333-333333333333",
        }

    monkeypatch.setattr(register_store, "request_json", fake_request_json)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert calls == ["/stores/registration"]
    assert "Код должен состоять из шести цифр." in output


def test_main_handles_keyboard_interrupt(monkeypatch, capsys):
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    def interrupt_input(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt_input)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert "Операция не завершена." in output
    assert "KeyboardInterrupt" not in output


def test_main_allows_new_registration_with_legacy_environment_key(monkeypatch, capsys):
    monkeypatch.setenv("STORE_API_KEY", "existing-environment-secret")
    monkeypatch.setattr(
        register_store, "load_configuration", lambda: "http://localhost:8000"
    )

    def stop_at_input(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", stop_at_input)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert "Операция не завершена." in output
    assert "Повторная регистрация не требуется." not in output


def test_main_allows_new_registration_with_legacy_env_file_key(
    tmp_path, monkeypatch, capsys
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'STORE_API_KEY="existing-file-secret"\n',
        encoding="utf-8",
    )

    monkeypatch.setattr(register_store, "ENV_FILE", env_file)
    monkeypatch.delenv("STORE_API_KEY", raising=False)
    monkeypatch.setattr(
        register_store, "load_configuration", lambda: "http://localhost:8000"
    )

    def stop_at_input(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", stop_at_input)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 1
    assert "Операция не завершена." in output
    assert "Повторная регистрация не требуется." not in output


@pytest.mark.parametrize("status", ["expired", "not_found"])
def test_main_starts_new_registration_after_stale_request(status, monkeypatch, capsys):
    request_id = "33333333-3333-4333-8333-333333333333"
    env_file = register_store.ENV_FILE
    env_file.write_text(
        f"STORE_REGISTRATION_REQUEST_ID={request_id}\n",
        encoding="utf-8",
    )

    inputs = iter(["New Store", "new@example.com", "", "123456"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(
        register_store,
        "load_configuration",
        lambda: "http://localhost:8000",
    )

    credential = {
        "credential_id": "11111111-1111-4111-8111-111111111111",
        "store_id": "22222222-2222-4222-8222-222222222222",
        "secret_key": "test-secret-key",
        "created_at": "2026-12-20T12:00:00Z",
    }
    calls = []

    def fake_request_json(base_url, endpoint, payload, expected_status, **kwargs):
        calls.append(endpoint)
        if endpoint.endswith("/status"):
            return {"status": status}
        if endpoint == "/stores/registration":
            return {"request_id": "44444444-4444-4444-8444-444444444444"}
        if endpoint == "/stores/registration/confirm":
            return credential
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    class FakeVault:
        def save(self, **values):
            pass

    monkeypatch.setattr(register_store, "request_json", fake_request_json)
    monkeypatch.setattr(register_store, "EncryptedStoreCredentialVault", FakeVault)
    monkeypatch.setattr(register_store, "update_env_file", lambda values: None)

    result = register_store.main()
    output = capsys.readouterr().out

    assert result == 0
    assert "неизвестный статус" not in output
    assert "/stores/registration" in calls
    assert "/stores/registration/confirm" in calls
