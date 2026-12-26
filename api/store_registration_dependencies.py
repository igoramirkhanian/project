from api.confirmation_challenge_provider import (
    get_confirmation_challenge_provider,
)
from api.dependencies import get_purchase_database_path
from api.email_payload_cipher_provider import get_email_payload_cipher
from application.confirm_store_registration_use_case import (
    ConfirmStoreRegistrationUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from application.create_store_registration_request_use_case import (
    CreateStoreRegistrationRequestUseCase,
)
from application.resend_store_registration_confirmation_use_case import (
    ResendStoreRegistrationConfirmationUseCase,
)
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_registration_request_repository import (
    SQLiteStoreRegistrationRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork


def get_confirm_store_registration_use_case() -> ConfirmStoreRegistrationUseCase:
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    store_repository = SQLiteStoreRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    registration_repository = SQLiteStoreRegistrationRequestRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    credential_repository = SQLiteStoreCredentialRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    credential_use_case = CreateStoreCredentialUseCase(
        store_repository=store_repository,
        credential_repository=credential_repository,
    )

    return ConfirmStoreRegistrationUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        credential_use_case=credential_use_case,
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_create_store_registration_request_use_case() -> (
    CreateStoreRegistrationRequestUseCase
):
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    return CreateStoreRegistrationRequestUseCase(
        registration_repository=SQLiteStoreRegistrationRequestRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        store_repository=SQLiteStoreRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        email_outbox_repository=SQLiteEmailOutboxRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        email_payload_cipher=get_email_payload_cipher(),
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_resend_store_registration_confirmation_use_case() -> (
    ResendStoreRegistrationConfirmationUseCase
):
    database_path = get_purchase_database_path()
    unit_of_work = SQLiteUnitOfWork(database_path)

    return ResendStoreRegistrationConfirmationUseCase(
        registration_repository=SQLiteStoreRegistrationRequestRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        store_repository=SQLiteStoreRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        email_outbox_repository=SQLiteEmailOutboxRepository(
            database_path,
            unit_of_work=unit_of_work,
        ),
        email_payload_cipher=get_email_payload_cipher(),
        unit_of_work=unit_of_work,
        challenge_provider=get_confirmation_challenge_provider(),
    )


def get_store_registration_status_use_case():
    from application.get_store_registration_status_use_case import (
        GetStoreRegistrationStatusUseCase,
    )

    database_path = get_purchase_database_path()
    return GetStoreRegistrationStatusUseCase(
        registration_repository=SQLiteStoreRegistrationRequestRepository(
            database_path,
        ),
    )
