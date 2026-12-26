import pytest

from api.confirmation_challenge_provider import (
    get_confirmation_challenge_provider,
)
from infrastructure.hmac_confirmation_challenge_provider import (
    HmacConfirmationChallengeProvider,
)


def test_provider_creates_challenge_provider_with_valid_environment_key(
    monkeypatch,
):
    pepper = "a" * 32
    monkeypatch.setenv("REGISTRATION_CODE_PEPPER", pepper)

    provider = get_confirmation_challenge_provider()

    assert isinstance(provider, HmacConfirmationChallengeProvider)
    assert len(provider.digest("123456")) == 64


def test_provider_rejects_missing_environment_key(monkeypatch):
    monkeypatch.delenv("REGISTRATION_CODE_PEPPER", raising=False)

    with pytest.raises(RuntimeError) as error:
        get_confirmation_challenge_provider()

    assert str(error.value) == "REGISTRATION_CODE_PEPPER is not configured"


def test_provider_rejects_empty_environment_key(monkeypatch):
    monkeypatch.setenv("REGISTRATION_CODE_PEPPER", "")

    with pytest.raises(RuntimeError) as error:
        get_confirmation_challenge_provider()

    assert str(error.value) == "REGISTRATION_CODE_PEPPER is not configured"


def test_provider_rejects_short_environment_key(monkeypatch):
    secret = "short-test-pepper"
    monkeypatch.setenv("REGISTRATION_CODE_PEPPER", secret)

    with pytest.raises(RuntimeError) as error:
        get_confirmation_challenge_provider()

    assert str(error.value) == "REGISTRATION_CODE_PEPPER is invalid"
    assert secret not in str(error.value)


def test_provider_rejects_short_non_ascii_environment_key(monkeypatch):
    secret = "ключ"
    monkeypatch.setenv("REGISTRATION_CODE_PEPPER", secret)

    with pytest.raises(RuntimeError) as error:
        get_confirmation_challenge_provider()

    assert str(error.value) == "REGISTRATION_CODE_PEPPER is invalid"
    assert secret not in str(error.value)
