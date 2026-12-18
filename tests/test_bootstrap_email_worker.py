from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from application.send_pending_emails_use_case import (
    SendPendingEmailsUseCase,
)
from bootstrap_email_worker import create_send_pending_emails_use_case
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)
from infrastructure.smtp_email_sender import SMTPEmailSender
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)


@pytest.fixture
def worker_environment(monkeypatch, tmp_path):
    database_path = tmp_path / "worker.db"

    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USERNAME", "worker@example.test")
    monkeypatch.setenv("SMTP_PASSWORD", "test-secret")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.test")
    monkeypatch.setenv("SMTP_SECURITY", "ssl")
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))

    return database_path


def test_bootstrap_creates_email_worker(worker_environment):
    use_case = create_send_pending_emails_use_case()

    assert isinstance(use_case, SendPendingEmailsUseCase)
    assert isinstance(
        use_case._email_outbox_repository,
        SQLiteEmailOutboxRepository,
    )
    assert isinstance(
        use_case._email_payload_cipher,
        FernetEmailPayloadCipher,
    )
    assert isinstance(use_case._email_sender, SMTPEmailSender)


def test_bootstrap_uses_configured_database_path(worker_environment):
    use_case = create_send_pending_emails_use_case()

    repository = use_case._email_outbox_repository

    assert isinstance(repository, SQLiteEmailOutboxRepository)
    assert repository.database_path == str(worker_environment)


def test_bootstrap_uses_default_database_path(
    monkeypatch,
    worker_environment,
):
    monkeypatch.delenv("PURCHASES_DATABASE_PATH")

    use_case = create_send_pending_emails_use_case()

    repository = use_case._email_outbox_repository

    assert isinstance(repository, SQLiteEmailOutboxRepository)

    expected_path = Path(__file__).resolve().parents[1] / "purchases.db"

    assert repository.database_path == str(expected_path)


def test_bootstrap_rejects_missing_encryption_key(
    monkeypatch,
    worker_environment,
):
    monkeypatch.delenv("EMAIL_ENCRYPTION_KEY")

    with pytest.raises(
        RuntimeError,
        match="EMAIL_ENCRYPTION_KEY is not configured",
    ):
        create_send_pending_emails_use_case()


def test_bootstrap_rejects_invalid_encryption_key(
    monkeypatch,
    worker_environment,
):
    monkeypatch.setenv("EMAIL_ENCRYPTION_KEY", "invalid-test-key")

    with pytest.raises(RuntimeError, match="EMAIL_ENCRYPTION_KEY is invalid"):
        create_send_pending_emails_use_case()
