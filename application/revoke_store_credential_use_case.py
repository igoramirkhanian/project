from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from application.store_credential_repository import (
    StoreCredentialRepository,
)


class RevokeStoreCredentialUseCase:
    def __init__(
        self,
        credential_repository: StoreCredentialRepository,
    ):
        self.credential_repository = credential_repository

    def execute(
        self,
        store_id: UUID,
        credential_id: UUID,
    ) -> None:
        credential = self.credential_repository.get_by_id(credential_id)

        if credential is None or credential.store_id != store_id:
            raise ValueError("Credential not found")

        if not credential.is_active:
            raise ValueError("Credential already revoked")

        revoked_credential = replace(
            credential,
            revoked_at=datetime.now(UTC),
        )

        self.credential_repository.update(revoked_credential)
