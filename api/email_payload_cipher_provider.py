import os

from application.email_payload_cipher import EmailPayloadCipher
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)


def get_email_payload_cipher() -> EmailPayloadCipher:
    """Создать шифратор на основе ключа из переменной окружения."""
    key = os.getenv("EMAIL_ENCRYPTION_KEY")

    if not key:
        raise RuntimeError("EMAIL_ENCRYPTION_KEY is not configured")

    try:
        return FernetEmailPayloadCipher(key)
    except (ValueError, UnicodeEncodeError):
        raise RuntimeError("EMAIL_ENCRYPTION_KEY is invalid") from None
