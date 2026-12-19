from api.dependencies import get_purchase_database_path
from application.confirm_store_registration_use_case import (
    ConfirmStoreRegistrationUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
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
    )
