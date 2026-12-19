import os
from pathlib import Path

from application.send_pending_emails_use_case import (
    SendPendingEmailsUseCase,
)
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)
from infrastructure.smtp_email_sender_provider import (
    get_smtp_email_sender,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)


def create_send_pending_emails_use_case() -> SendPendingEmailsUseCase:
    """Собрать Use Case для отдельного почтового Worker."""
    encryption_key = os.getenv("EMAIL_ENCRYPTION_KEY")

    if not encryption_key:
        raise RuntimeError("EMAIL_ENCRYPTION_KEY is not configured")

    try:
        cipher = FernetEmailPayloadCipher(encryption_key)
    except (ValueError, UnicodeEncodeError):
        raise RuntimeError("EMAIL_ENCRYPTION_KEY is invalid") from None

    database_path = os.getenv("PURCHASES_DATABASE_PATH")

    if database_path:
        resolved_database_path = Path(database_path)
    else:
        resolved_database_path = Path(__file__).resolve().parent / "purchases.db"

    repository = SQLiteEmailOutboxRepository(resolved_database_path)
    sender = get_smtp_email_sender()

    return SendPendingEmailsUseCase(
        email_outbox_repository=repository,
        email_payload_cipher=cipher,
        email_sender=sender,
    )
