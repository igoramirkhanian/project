import hmac
from dataclasses import dataclass
from uuid import UUID

from application.credential_rotation_repository import (
    CredentialRotationRepository,
)
from application.store_credential_repository import StoreCredentialRepository
from domain.credential_rotation_status import CredentialRotationStatus
from domain.store_credential import StoreCredential


@dataclass(frozen=True)
class CredentialRotationStatusResult:
    status: str
    credential: StoreCredential | None = None


class GetCredentialRotationStatusUseCase:
    def __init__(
        self,
        rotation_repository: CredentialRotationRepository,
        credential_repository: StoreCredentialRepository,
    ):
        self.rotation_repository = rotation_repository
        self.credential_repository = credential_repository

    def execute(
        self,
        operation_id: UUID,
        new_key_hash: str,
    ) -> CredentialRotationStatusResult:
        request = self.rotation_repository.get_by_operation_id(operation_id)

        if request is None or not hmac.compare_digest(
            request.new_key_hash,
            new_key_hash,
        ):
            return CredentialRotationStatusResult("not_found")

        if request.status == CredentialRotationStatus.COMPLETED:
            credential = self.credential_repository.get_by_key_hash(
                request.new_key_hash
            )
            if credential is None or not credential.is_active:
                return CredentialRotationStatusResult("not_found")

            return CredentialRotationStatusResult(
                status="completed",
                credential=credential,
            )

        return CredentialRotationStatusResult(request.status.value)
