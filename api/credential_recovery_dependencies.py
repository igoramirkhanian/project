from api.confirmation_challenge_provider import (
    get_confirmation_challenge_provider,
)
from api.dependencies import get_purchase_database_path
from api.email_payload_cipher_provider import get_email_payload_cipher
from application.confirm_credential_recovery_use_case import (
    ConfirmCredentialRecoveryUseCase,
)
from application.create_credential_recovery_request_use_case import (
    CreateCredentialRecoveryRequestUseCase,
)
from application.get_credential_recovery_status_use_case import (
    GetCredentialRecoveryStatusUseCase,
)
from infrastructure.email_credential_recovery_notifier import (
    EmailCredentialRecoveryNotifier,
)
from infrastructure.sqlite_credential_recovery_repository import (
    SQLiteCredentialRecoveryRepository,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def get_create_credential_recovery_request_use_case():
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    recovery_repository = SQLiteCredentialRecoveryRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    credential_repository = SQLiteStoreCredentialRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    email_outbox_repository = SQLiteEmailOutboxRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    notifier = EmailCredentialRecoveryNotifier(
        email_outbox_repository=email_outbox_repository,
        email_payload_cipher=get_email_payload_cipher(),
    )

    return CreateCredentialRecoveryRequestUseCase(
        recovery_repository=recovery_repository,
        store_repository=store_repository,
        credential_repository=credential_repository,
        email_outbox_repository=email_outbox_repository,
        notifier=notifier,
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_confirm_credential_recovery_use_case():
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    return ConfirmCredentialRecoveryUseCase(
        recovery_repository=SQLiteCredentialRecoveryRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        store_repository=SQLiteStoreRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        credential_repository=SQLiteStoreCredentialRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_credential_recovery_status_use_case():
    database_path = get_purchase_database_path()

    return GetCredentialRecoveryStatusUseCase(
        recovery_repository=SQLiteCredentialRecoveryRepository(database_path),
    )
