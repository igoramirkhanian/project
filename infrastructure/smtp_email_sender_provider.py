import os

from application.email_sender import EmailSender
from infrastructure.smtp_email_sender import SMTPEmailSender


def get_smtp_email_sender() -> EmailSender:
    """Создать SMTP-отправитель из переменных окружения."""
    host = os.getenv("SMTP_HOST", "").strip()
    port_value = os.getenv("SMTP_PORT", "")
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    from_email = os.getenv("SMTP_FROM_EMAIL", "").strip()
    security = os.getenv("SMTP_SECURITY", "")

    if not host:
        raise RuntimeError("SMTP_HOST is not configured")

    if not port_value:
        raise RuntimeError("SMTP_PORT is not configured")

    try:
        port = int(port_value)
    except ValueError:
        raise RuntimeError("SMTP_PORT must be an integer") from None

    if not username:
        raise RuntimeError("SMTP_USERNAME is not configured")

    if not password:
        raise RuntimeError("SMTP_PASSWORD is not configured")

    if not from_email:
        raise RuntimeError("SMTP_FROM_EMAIL is not configured")

    if security not in {"ssl", "starttls"}:
        raise RuntimeError("SMTP_SECURITY must be ssl or starttls")

    try:
        return SMTPEmailSender(
            host=host,
            port=port,
            username=username,
            password=password,
            from_email=from_email,
            security=security,
        )
    except ValueError:
        raise RuntimeError("SMTP configuration is invalid") from None
