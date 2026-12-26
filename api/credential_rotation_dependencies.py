from api.confirmation_challenge_provider import (
    get_confirmation_challenge_provider,
)
from api.dependencies import get_purchase_database_path
from api.email_payload_cipher_provider import get_email_payload_cipher
from application.confirm_credential_rotation_use_case import (
    ConfirmCredentialRotationUseCase,
)
from application.create_credential_rotation_request_use_case import (
    CreateCredentialRotationRequestUseCase,
)
from infrastructure.email_confirmation_notifier import EmailConfirmationNotifier
from infrastructure.sqlite_credential_rotation_repository import (
    SQLiteCredentialRotationRepository,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def get_create_credential_rotation_request_use_case():
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    rotation_repository = SQLiteCredentialRotationRepository(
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

    notifier = EmailConfirmationNotifier(
        email_outbox_repository=email_outbox_repository,
        email_payload_cipher=get_email_payload_cipher(),
    )

    return CreateCredentialRotationRequestUseCase(
        rotation_repository=rotation_repository,
        store_repository=store_repository,
        credential_repository=credential_repository,
        email_outbox_repository=email_outbox_repository,
        notifier=notifier,
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_confirm_credential_rotation_use_case():
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    return ConfirmCredentialRotationUseCase(
        rotation_repository=SQLiteCredentialRotationRepository(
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
