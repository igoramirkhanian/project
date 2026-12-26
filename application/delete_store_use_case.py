from uuid import UUID

from application.store_credential_vault import StoreCredentialVault
from application.store_deletion_repository import StoreDeletionRepository


class DeleteStoreUseCase:
    def __init__(
        self,
        repository: StoreDeletionRepository,
        credential_vault: StoreCredentialVault,
    ):
        self.repository = repository
        self.credential_vault = credential_vault

    def execute(self, store_id: UUID) -> bool:
        store_deleted = self.repository.delete_store(store_id)

        try:
            credential_deleted = self.credential_vault.delete(str(store_id))
        except Exception as error:
            raise RuntimeError(
                "Store deletion could not be completed because the local "
                "API credential could not be deleted. Retry using the same "
                "store ID."
            ) from error

        if store_deleted or credential_deleted:
            return True

        raise ValueError("Store not found")
