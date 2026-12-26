from typing import cast

from cryptography.fernet import Fernet

from application.confirm_store_deletion_use_case import (
    ConfirmStoreDeletionUseCase,
)
from application.create_store_deletion_request_use_case import (
    CreateStoreDeletionRequestUseCase,
)
from application.delete_store_use_case import DeleteStoreUseCase
from application.get_store_deletion_request_use_case import (
    GetStoreDeletionRequestUseCase,
)
from bootstrap_store_deletion import create_store_deletion_use_cases
from infrastructure.email_store_deletion_notifier import (
    EmailStoreDeletionNotifier,
)
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_deletion_repository import (
    SQLiteStoreDeletionRepository,
)
from infrastructure.sqlite_store_deletion_request_repository import (
    SQLiteStoreDeletionRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def test_bootstrap_creates_store_deletion_use_cases(monkeypatch, tmp_path):
    database_path = tmp_path / "deletion.db"
    database_path.touch()

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    (
        create_request_use_case,
        get_request_use_case,
        confirm_request_use_case,
    ) = create_store_deletion_use_cases()

    assert isinstance(
        create_request_use_case,
        CreateStoreDeletionRequestUseCase,
    )
    assert isinstance(
        get_request_use_case,
        GetStoreDeletionRequestUseCase,
    )
    assert isinstance(
        confirm_request_use_case,
        ConfirmStoreDeletionUseCase,
    )

    assert database_path.is_file()


def test_bootstrap_uses_sqlite_repositories(monkeypatch, tmp_path):
    database_path = tmp_path / "deletion.db"
    database_path.touch()

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    create_request, get_request, confirm_request = create_store_deletion_use_cases()

    assert isinstance(
        create_request.store_repository,
        SQLiteStoreRepository,
    )
    assert isinstance(
        create_request.deletion_request_repository,
        SQLiteStoreDeletionRequestRepository,
    )
    assert isinstance(
        create_request.email_outbox_repository,
        SQLiteEmailOutboxRepository,
    )
    assert isinstance(
        create_request.notifier,
        EmailStoreDeletionNotifier,
    )
    assert isinstance(
        create_request.notifier.email_payload_cipher,
        FernetEmailPayloadCipher,
    )

    assert isinstance(
        get_request.deletion_request_repository,
        SQLiteStoreDeletionRequestRepository,
    )
    assert isinstance(
        get_request.store_repository,
        SQLiteStoreRepository,
    )

    assert isinstance(
        confirm_request.deletion_request_repository,
        SQLiteStoreDeletionRequestRepository,
    )
    assert isinstance(
        confirm_request.unit_of_work,
        SQLiteUnitOfWork,
    )
    assert isinstance(
        cast(DeleteStoreUseCase, confirm_request.delete_store_use_case).repository,
        SQLiteStoreDeletionRepository,
    )


def test_bootstrap_shares_one_unit_of_work(monkeypatch, tmp_path):
    database_path = tmp_path / "deletion.db"
    database_path.touch()

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    create_request, get_request, confirm_request = create_store_deletion_use_cases()

    unit_of_work = create_request.unit_of_work

    assert (
        cast(SQLiteStoreRepository, create_request.store_repository).unit_of_work
        is unit_of_work
    )
    assert (
        cast(
            SQLiteStoreDeletionRequestRepository,
            create_request.deletion_request_repository,
        ).unit_of_work
        is unit_of_work
    )
    assert (
        cast(
            SQLiteEmailOutboxRepository, create_request.email_outbox_repository
        ).unit_of_work
        is unit_of_work
    )

    assert (
        cast(SQLiteStoreRepository, get_request.store_repository).unit_of_work
        is unit_of_work
    )
    assert (
        cast(
            SQLiteStoreDeletionRequestRepository,
            get_request.deletion_request_repository,
        ).unit_of_work
        is unit_of_work
    )

    assert confirm_request.unit_of_work is unit_of_work
    assert (
        cast(
            SQLiteStoreDeletionRequestRepository,
            confirm_request.deletion_request_repository,
        ).unit_of_work
        is unit_of_work
    )
    assert (
        cast(
            SQLiteStoreDeletionRepository,
            cast(
                DeleteStoreUseCase,
                confirm_request.delete_store_use_case,
            ).repository,
        ).unit_of_work
        is unit_of_work
    )


def test_bootstrap_rejects_missing_encryption_key(
    monkeypatch,
    tmp_path,
):
    database_path = tmp_path / "deletion.db"
    database_path.touch()

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.delenv("EMAIL_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    import pytest

    with pytest.raises(
        RuntimeError,
        match="EMAIL_ENCRYPTION_KEY is not configured",
    ):
        create_store_deletion_use_cases()


def test_bootstrap_rejects_missing_registration_pepper(
    monkeypatch,
    tmp_path,
):
    database_path = tmp_path / "deletion.db"
    database_path.touch()

    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.delenv("REGISTRATION_CODE_PEPPER", raising=False)

    import pytest

    with pytest.raises(
        RuntimeError,
        match="REGISTRATION_CODE_PEPPER is not configured",
    ):
        create_store_deletion_use_cases()


def test_bootstrap_uses_missing_vault_when_vault_files_are_absent(
    monkeypatch,
    tmp_path,
):
    from bootstrap_store_deletion import MissingCredentialVault

    database_path = tmp_path / "deletion.db"
    database_path.touch()

    vault_directory = tmp_path / "vault"

    monkeypatch.setattr(
        "bootstrap_store_deletion.VAULT_DIRECTORY",
        vault_directory,
    )
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    _, _, confirm_request = create_store_deletion_use_cases()

    assert isinstance(
        cast(
            DeleteStoreUseCase, confirm_request.delete_store_use_case
        ).credential_vault,
        MissingCredentialVault,
    )
    assert not vault_directory.exists()


def test_bootstrap_rejects_incomplete_vault(
    monkeypatch,
    tmp_path,
):
    import pytest

    database_path = tmp_path / "deletion.db"
    database_path.touch()

    vault_directory = tmp_path / "vault"
    vault_directory.mkdir()
    (vault_directory / "store_credentials.db").touch()

    monkeypatch.setattr(
        "bootstrap_store_deletion.VAULT_DIRECTORY",
        vault_directory,
    )
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    with pytest.raises(
        RuntimeError,
        match="Локальное хранилище ключей неполное",
    ):
        create_store_deletion_use_cases()


def test_bootstrap_uses_encrypted_vault_when_both_files_exist(
    monkeypatch,
    tmp_path,
):
    from infrastructure.encrypted_store_credential_vault import (
        EncryptedStoreCredentialVault,
    )

    database_path = tmp_path / "deletion.db"
    database_path.touch()

    vault_directory = tmp_path / "vault"
    vault_directory.mkdir()
    (vault_directory / "store_credentials.db").touch()
    (vault_directory / "encryption.key").write_bytes(Fernet.generate_key())

    monkeypatch.setattr(
        "bootstrap_store_deletion.VAULT_DIRECTORY",
        vault_directory,
    )
    monkeypatch.setenv("PURCHASES_DATABASE_PATH", str(database_path))
    monkeypatch.setenv(
        "EMAIL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv(
        "REGISTRATION_CODE_PEPPER",
        "test-registration-code-pepper-1234567890",
    )

    _, _, confirm_request = create_store_deletion_use_cases()

    assert isinstance(
        cast(
            DeleteStoreUseCase, confirm_request.delete_store_use_case
        ).credential_vault,
        EncryptedStoreCredentialVault,
    )
