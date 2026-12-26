from typing import Any, cast
from unittest.mock import ANY, MagicMock

import pytest

from infrastructure.smtp_email_sender import SMTPEmailSender


def create_sender(security):
    return SMTPEmailSender(
        host="smtp.example.com",
        port=465 if security == "ssl" else 587,
        username="worker@example.com",
        password="test-password",
        from_email="worker@example.com",
        security=security,
    )


def test_send_email_uses_smtp_ssl(monkeypatch):
    smtp_connection = MagicMock()
    smtp_ssl = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp_ssl,
    )

    sender = create_sender("ssl")

    sender.send(
        "store@example.com",
        "Confirm registration",
        "Confirmation message",
    )

    smtp_ssl.assert_called_once_with(
        "smtp.example.com",
        465,
        timeout=10,
        context=ANY,
    )
    smtp_connection.login.assert_called_once_with(
        "worker@example.com",
        "test-password",
    )
    smtp_connection.send_message.assert_called_once()

    sent_message = smtp_connection.send_message.call_args.args[0]

    assert sent_message["To"] == "store@example.com"
    assert sent_message["From"] == "worker@example.com"
    assert sent_message["Subject"] == "Confirm registration"
    assert sent_message.get_content().strip() == "Confirmation message"

    smtp_connection.quit.assert_called_once()


def test_send_email_uses_starttls(monkeypatch):
    smtp_connection = MagicMock()
    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP",
        smtp,
    )

    sender = create_sender("starttls")

    sender.send(
        "store@example.com",
        "Confirm registration",
        "Confirmation message",
    )

    smtp.assert_called_once_with(
        "smtp.example.com",
        587,
        timeout=10,
    )
    smtp_connection.starttls.assert_called_once()
    smtp_connection.login.assert_called_once_with(
        "worker@example.com",
        "test-password",
    )
    smtp_connection.send_message.assert_called_once()
    smtp_connection.quit.assert_called_once()


def test_send_email_converts_temporary_smtp_error(monkeypatch):
    import smtplib

    from application.email_delivery_error import EmailDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPDataError(
        450,
        b"Temporary failure",
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    import pytest

    with pytest.raises(EmailDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


def test_send_email_rejects_authentication_error(monkeypatch):
    import smtplib

    from infrastructure.smtp_email_sender import SMTPConfigurationError

    smtp_connection = MagicMock()
    smtp_connection.login.side_effect = smtplib.SMTPAuthenticationError(
        535,
        b"Authentication failed",
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    import pytest

    with pytest.raises(SMTPConfigurationError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


def test_send_email_rejects_permanent_smtp_error(monkeypatch):
    import smtplib

    from infrastructure.smtp_email_sender import SMTPPermanentDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPDataError(
        550,
        b"Mailbox unavailable",
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    import pytest

    with pytest.raises(SMTPPermanentDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


def test_send_email_converts_timeout_to_delivery_error(monkeypatch):
    import pytest

    from application.email_delivery_error import EmailDeliveryError

    smtp = MagicMock(side_effect=TimeoutError("Connection timed out"))
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    with pytest.raises(EmailDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )


def test_send_email_rejects_unsupported_starttls(monkeypatch):
    import smtplib

    import pytest

    from infrastructure.smtp_email_sender import SMTPConfigurationError

    smtp_connection = MagicMock()
    smtp_connection.starttls.side_effect = smtplib.SMTPNotSupportedError(
        "STARTTLS is not supported"
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP",
        smtp,
    )

    sender = create_sender("starttls")

    with pytest.raises(SMTPConfigurationError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


def test_send_email_converts_temporary_recipient_refusal(monkeypatch):
    import smtplib

    import pytest

    from application.email_delivery_error import EmailDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPRecipientsRefused(
        {"store@example.com": (450, b"Temporary failure")}
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    with pytest.raises(EmailDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )


def test_send_email_rejects_permanent_recipient_refusal(monkeypatch):
    import smtplib

    import pytest

    from infrastructure.smtp_email_sender import SMTPPermanentDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPRecipientsRefused(
        {"store@example.com": (550, b"Mailbox unavailable")}
    )

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    with pytest.raises(SMTPPermanentDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )


def test_send_email_does_not_mask_delivery_error_when_quit_fails(
    monkeypatch,
):
    import smtplib

    import pytest

    from application.email_delivery_error import EmailDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPDataError(
        450,
        b"Temporary failure",
    )
    smtp_connection.quit.side_effect = RuntimeError("Unexpected quit error")

    smtp = MagicMock(return_value=smtp_connection)
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp,
    )

    sender = create_sender("ssl")

    with pytest.raises(EmailDeliveryError):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        ("host", " ", "SMTP host must not be empty"),
        ("username", " ", "SMTP username must not be empty"),
        ("password", "", "SMTP password must not be empty"),
        ("from_email", " ", "SMTP sender address must not be empty"),
        ("security", "tls", "Unsupported SMTP security mode"),
    ],
)
def test_smtp_sender_rejects_invalid_configuration(
    field,
    value,
    expected_error,
):
    configuration = {
        "host": "smtp.example.com",
        "port": 587,
        "username": "worker@example.com",
        "password": "test-password",
        "from_email": "worker@example.com",
        "security": "starttls",
    }
    configuration[field] = value

    with pytest.raises(ValueError, match=expected_error):
        SMTPEmailSender(**cast(Any, configuration))


def test_send_email_converts_server_disconnection_to_delivery_error(
    monkeypatch,
):
    import smtplib

    from application.email_delivery_error import EmailDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPServerDisconnected(
        "Connection unexpectedly closed"
    )

    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        MagicMock(return_value=smtp_connection),
    )

    sender = create_sender("ssl")

    with pytest.raises(EmailDeliveryError, match="SMTP connection failed temporarily"):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


def test_send_email_rejects_generic_smtp_exception(monkeypatch):
    import smtplib

    from infrastructure.smtp_email_sender import SMTPPermanentDeliveryError

    smtp_connection = MagicMock()
    smtp_connection.send_message.side_effect = smtplib.SMTPException(
        "Unexpected SMTP failure"
    )

    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        MagicMock(return_value=smtp_connection),
    )

    sender = create_sender("ssl")

    with pytest.raises(SMTPPermanentDeliveryError, match="SMTP delivery failed"):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_connection.quit.assert_called_once()


@pytest.mark.parametrize("port", [0, 65536])
def test_smtp_sender_rejects_invalid_port(port):
    with pytest.raises(
        ValueError,
        match="SMTP port must be between 1 and 65535",
    ):
        SMTPEmailSender(
            host="smtp.example.com",
            port=port,
            username="worker@example.com",
            password="test-password",
            from_email="worker@example.com",
            security="starttls",
        )


def test_send_email_does_not_cleanup_when_connection_creation_fails(
    monkeypatch,
):
    smtp_ssl = MagicMock(side_effect=RuntimeError("Unexpected initialization error"))
    monkeypatch.setattr(
        "infrastructure.smtp_email_sender.smtplib.SMTP_SSL",
        smtp_ssl,
    )

    sender = create_sender("ssl")

    with pytest.raises(RuntimeError, match="Unexpected initialization error"):
        sender.send(
            "store@example.com",
            "Confirm registration",
            "Confirmation message",
        )

    smtp_ssl.assert_called_once()
