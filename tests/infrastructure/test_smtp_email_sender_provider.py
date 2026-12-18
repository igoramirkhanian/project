import pytest

from infrastructure.smtp_email_sender import SMTPEmailSender
from infrastructure.smtp_email_sender_provider import (
    get_smtp_email_sender,
)


@pytest.fixture
def smtp_environment(monkeypatch):
    settings = {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "465",
        "SMTP_USERNAME": "worker@example.test",
        "SMTP_PASSWORD": "test-secret-password",
        "SMTP_FROM_EMAIL": "noreply@example.test",
        "SMTP_SECURITY": "ssl",
    }

    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    return settings


def test_provider_creates_sender_from_environment(smtp_environment):
    sender = get_smtp_email_sender()

    assert isinstance(sender, SMTPEmailSender)


@pytest.mark.parametrize(
    ("variable", "expected_error"),
    [
        ("SMTP_HOST", "SMTP_HOST is not configured"),
        ("SMTP_PORT", "SMTP_PORT is not configured"),
        ("SMTP_USERNAME", "SMTP_USERNAME is not configured"),
        ("SMTP_PASSWORD", "SMTP_PASSWORD is not configured"),
        ("SMTP_FROM_EMAIL", "SMTP_FROM_EMAIL is not configured"),
        ("SMTP_SECURITY", "SMTP_SECURITY must be ssl or starttls"),
    ],
)
def test_provider_rejects_missing_settings(
    monkeypatch,
    smtp_environment,
    variable,
    expected_error,
):
    monkeypatch.delenv(variable)

    with pytest.raises(RuntimeError, match=expected_error):
        get_smtp_email_sender()


@pytest.mark.parametrize("port", ["abc", "0", "65536", "-1"])
def test_provider_rejects_invalid_port(
    monkeypatch,
    smtp_environment,
    port,
):
    monkeypatch.setenv("SMTP_PORT", port)

    with pytest.raises(RuntimeError):
        get_smtp_email_sender()


@pytest.mark.parametrize("security", ["", "tls", "plain", "SSL"])
def test_provider_rejects_unsupported_security(
    monkeypatch,
    smtp_environment,
    security,
):
    monkeypatch.setenv("SMTP_SECURITY", security)

    with pytest.raises(RuntimeError):
        get_smtp_email_sender()


def test_provider_does_not_expose_password_in_configuration_errors(
    monkeypatch,
    smtp_environment,
):
    password = smtp_environment["SMTP_PASSWORD"]
    monkeypatch.setenv("SMTP_PORT", "invalid")

    with pytest.raises(RuntimeError) as error:
        get_smtp_email_sender()

    assert password not in str(error.value)
