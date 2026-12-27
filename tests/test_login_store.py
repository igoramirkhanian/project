import json

import login_store

STORE_ID = "87654321-4321-8765-4321-876543218765"
CREDENTIAL_ID = "12345678-1234-5678-1234-567812345678"
API_KEY = "test-api-key"


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(
            {
                "store_id": STORE_ID,
                "credential_id": CREDENTIAL_ID,
                "message": "Вход выполнен!",
            }
        ).encode("utf-8")


class FakeVault:
    def __init__(self):
        self.saves = []
        self.delete_calls = 0

    def save(self, **kwargs):
        self.saves.append(kwargs)

    def delete(self, store_id):
        self.delete_calls += 1
        return True


def test_login_sends_credentials_and_saves_api_key(monkeypatch):
    vault = FakeVault()
    captured = {}

    monkeypatch.setattr(
        login_store,
        "EncryptedStoreCredentialVault",
        lambda: vault,
    )

    def fake_open(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(
        login_store,
        "open_without_redirects",
        fake_open,
    )

    login_store.login(
        "https://example.com",
        "owner@example.com",
        API_KEY,
    )

    assert captured["request"].full_url == ("https://example.com/stores/login")
    assert captured["request"].method == "POST"
    assert json.loads(captured["request"].data) == {
        "email": "owner@example.com",
        "api_key": API_KEY,
    }

    assert vault.saves == [
        {
            "store_id": STORE_ID,
            "credential_id": CREDENTIAL_ID,
            "api_key": API_KEY,
            "base_url": "https://example.com",
        }
    ]


def test_main_exits_without_deleting_saved_key(monkeypatch, capsys):
    vault = FakeVault()

    monkeypatch.setattr(
        login_store,
        "EncryptedStoreCredentialVault",
        lambda: vault,
    )
    monkeypatch.setattr(
        login_store,
        "load_configuration",
        lambda: "https://example.com",
    )
    monkeypatch.setattr(
        login_store,
        "open_without_redirects",
        lambda *_args, **_kwargs: FakeResponse(),
    )

    answers = iter(["owner@example.com", "2"])
    monkeypatch.setattr(
        "builtins.input",
        lambda _prompt: next(answers),
    )
    monkeypatch.setattr(
        login_store.getpass,
        "getpass",
        lambda _prompt: API_KEY,
    )

    assert login_store.main() == 0

    output = capsys.readouterr().out

    assert "Вход выполнен!" in output
    assert "Вы вышли из системы." in output
    assert len(vault.saves) == 1
    assert vault.delete_calls == 0
