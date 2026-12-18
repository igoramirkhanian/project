import pytest
from cryptography.fernet import Fernet

from api.email_payload_cipher_provider import get_email_payload_cipher
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)


def test_provider_creates_cipher_with_valid_environment_key(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", key)

    cipher = get_email_payload_cipher()

    assert isinstance(cipher, FernetEmailPayloadCipher)
    assert cipher.decrypt(cipher.encrypt(b"test")) == b"test"


def test_provider_rejects_missing_environment_key(monkeypatch):
    monkeypatch.delenv("EMAIL_ENCRYPTION_KEY", raising=False)

    with pytest.raises(RuntimeError) as error:
        get_email_payload_cipher()

    assert str(error.value) == "EMAIL_ENCRYPTION_KEY is not configured"


def test_provider_rejects_empty_environment_key(monkeypatch):
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", "")

    with pytest.raises(RuntimeError) as error:
        get_email_payload_cipher()

    assert str(error.value) == "EMAIL_ENCRYPTION_KEY is not configured"


def test_provider_rejects_invalid_environment_key(monkeypatch):
    secret = "invalid-test-encryption-key"
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", secret)

    with pytest.raises(RuntimeError) as error:
        get_email_payload_cipher()

    assert str(error.value) == "EMAIL_ENCRYPTION_KEY is invalid"
    assert secret not in str(error.value)


def test_provider_rejects_non_ascii_environment_key(monkeypatch):
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", "ключ")

    with pytest.raises(RuntimeError) as error:
        get_email_payload_cipher()

    assert str(error.value) == "EMAIL_ENCRYPTION_KEY is invalid"
