from uuid import UUID

from application.authenticate_store_use_case import (
    AuthenticateStoreUseCase,
)
from application.store_repository import StoreRepository


class LoginStoreUseCase:
    def __init__(
        self,
        store_repository: StoreRepository,
        authenticate_store_use_case: AuthenticateStoreUseCase,
    ):
        self.store_repository = store_repository
        self.authenticate_store_use_case = authenticate_store_use_case

    def execute(self, email: str, api_key: str) -> UUID:
        store_id, _ = self.execute_with_credential(email, api_key)
        return store_id

    def execute_with_credential(
        self,
        email: str,
        api_key: str,
    ) -> tuple[UUID, UUID]:
        normalized_email = email.strip().lower()

        if not normalized_email or not api_key:
            raise ValueError("Invalid email or API key")

        store = self.store_repository.get_by_email(normalized_email)

        if store is None:
            raise ValueError("Invalid email or API key")

        authenticated_store_id, credential_id = (
            self.authenticate_store_use_case.execute_with_credential(api_key)
        )

        if authenticated_store_id != store.id:
            raise ValueError("Invalid email or API key")

        return store.id, credential_id
