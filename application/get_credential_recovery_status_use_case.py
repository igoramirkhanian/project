from dataclasses import dataclass
from uuid import UUID

from application.credential_recovery_repository import (
    CredentialRecoveryRepository,
)


@dataclass(frozen=True)
class CredentialRecoveryStatusResult:
    status: str


class GetCredentialRecoveryStatusUseCase:
    def __init__(
        self,
        recovery_repository: CredentialRecoveryRepository,
    ) -> None:
        self.recovery_repository = recovery_repository

    def execute(
        self,
        operation_id: UUID,
    ) -> CredentialRecoveryStatusResult:
        request = self.recovery_repository.get_by_operation_id(operation_id)

        if request is None:
            return CredentialRecoveryStatusResult("not_found")

        return CredentialRecoveryStatusResult(request.status.value)
