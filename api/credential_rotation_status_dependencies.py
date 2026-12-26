from api.dependencies import get_purchase_database_path
from application.get_credential_rotation_status_use_case import (
    GetCredentialRotationStatusUseCase,
)
from infrastructure.sqlite_credential_rotation_repository import (
    SQLiteCredentialRotationRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)


def get_credential_rotation_status_use_case():
    database_path = get_purchase_database_path()

    return GetCredentialRotationStatusUseCase(
        rotation_repository=SQLiteCredentialRotationRepository(database_path),
        credential_repository=SQLiteStoreCredentialRepository(database_path),
    )
