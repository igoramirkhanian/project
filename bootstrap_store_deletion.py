from pathlib import Path

from api.confirmation_challenge_provider import (
    get_confirmation_challenge_provider,
)
from api.dependencies import get_purchase_database_path
from api.email_payload_cipher_provider import get_email_payload_cipher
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
from application.store_credential_vault import StoreCredentialVault
from infrastructure.email_store_deletion_notifier import (
    EmailStoreDeletionNotifier,
)
from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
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

VAULT_DIRECTORY = Path.home() / ".store_manager"


class MissingCredentialVault:
    def delete(self, store_id: str) -> bool:
        return False


def create_credential_vault() -> StoreCredentialVault:
    database_path = VAULT_DIRECTORY / "store_credentials.db"
    key_path = VAULT_DIRECTORY / "encryption.key"

    database_exists = database_path.is_file()
    key_exists = key_path.is_file()

    if not database_exists and not key_exists:
        return MissingCredentialVault()

    if database_exists != key_exists:
        raise RuntimeError(
            "Локальное хранилище ключей неполное. "
            "Удаление остановлено для защиты данных."
        )

    return EncryptedStoreCredentialVault(VAULT_DIRECTORY)


def create_store_deletion_use_cases():
    database_path = get_purchase_database_path()

    if not database_path.is_file():
        raise RuntimeError("Основная база данных не найдена.")

    unit_of_work = SQLiteUnitOfWork(database_path)

    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    deletion_request_repository = SQLiteStoreDeletionRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    email_outbox_repository = SQLiteEmailOutboxRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    notifier = EmailStoreDeletionNotifier(
        email_outbox_repository=email_outbox_repository,
        email_payload_cipher=get_email_payload_cipher(),
    )

    challenge_provider = get_confirmation_challenge_provider()

    create_request_use_case = CreateStoreDeletionRequestUseCase(
        deletion_request_repository=deletion_request_repository,
        store_repository=store_repository,
        email_outbox_repository=email_outbox_repository,
        notifier=notifier,
        unit_of_work=unit_of_work,
        challenge_provider=challenge_provider,
    )

    get_request_use_case = GetStoreDeletionRequestUseCase(
        deletion_request_repository=deletion_request_repository,
        store_repository=store_repository,
    )

    credential_vault = create_credential_vault()
    deletion_repository = SQLiteStoreDeletionRepository(unit_of_work)

    delete_store_use_case = DeleteStoreUseCase(
        repository=deletion_repository,
        credential_vault=credential_vault,
    )

    confirm_request_use_case = ConfirmStoreDeletionUseCase(
        deletion_request_repository=deletion_request_repository,
        delete_store_use_case=delete_store_use_case,
        unit_of_work=unit_of_work,
        challenge_provider=challenge_provider,
    )

    return (
        create_request_use_case,
        get_request_use_case,
        confirm_request_use_case,
    )
