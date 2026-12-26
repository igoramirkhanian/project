import hashlib
import hmac
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.credential_recovery_repository import (
    CredentialRecoveryRepository,
)
from application.store_credential_creation_result import (
    StoreCredentialCreationResult,
)
from application.store_credential_repository import (
    StoreCredentialRepository,
)
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.credential_recovery_status import CredentialRecoveryStatus
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus


class ConfirmCredentialRecoveryUseCase:
    MAX_FAILED_ATTEMPTS = 5

    def __init__(
        self,
        recovery_repository: CredentialRecoveryRepository,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] | None = None,
        key_generator: Callable[[], str] | None = None,
    ) -> None:
        self.recovery_repository = recovery_repository
        self.store_repository = store_repository
        self.credential_repository = credential_repository
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock or (lambda: datetime.now(UTC))
        self.key_generator = key_generator or (lambda: secrets.token_urlsafe(32))

    def execute(
        self,
        operation_id: UUID,
        code: str,
    ) -> StoreCredentialCreationResult:
        if not code or not code.strip():
            raise ValueError("Invalid or expired confirmation code")

        now = self.clock()
        invalid_confirmation = False
        result: StoreCredentialCreationResult | None = None

        with self.unit_of_work.transaction():
            request = self.recovery_repository.get_by_operation_id(operation_id)

            if request is None or request.status != CredentialRecoveryStatus.PENDING:
                invalid_confirmation = True

            elif now >= request.expires_at:
                self.recovery_repository.update(request.mark_expired(now))
                invalid_confirmation = True

            elif not hmac.compare_digest(
                request.challenge_hash,
                self.challenge_provider.digest(code),
            ):
                self.recovery_repository.update(
                    request.record_failed_attempt(self.MAX_FAILED_ATTEMPTS)
                )
                invalid_confirmation = True

            else:
                store = self.store_repository.get_by_id(request.store_id)
                credentials = self.credential_repository.get_by_store_id(
                    request.store_id
                )
                active_credentials = [item for item in credentials if item.is_active]

                if (
                    store is None
                    or store.status != StoreStatus.ACTIVE
                    or len(active_credentials) != 1
                ):
                    invalid_confirmation = True

                else:
                    old_credential = active_credentials[0]

                    secret_key = self.key_generator()
                    key_hash = hashlib.sha256(secret_key.encode()).hexdigest()

                    old_revoked = StoreCredential(
                        id=old_credential.id,
                        store_id=old_credential.store_id,
                        key_hash=old_credential.key_hash,
                        created_at=old_credential.created_at,
                        revoked_at=now,
                    )

                    self.credential_repository.update(old_revoked)

                    new_credential = StoreCredential.create(
                        store_id=request.store_id,
                        key_hash=key_hash,
                    )
                    self.credential_repository.save(new_credential)

                    self.recovery_repository.update(request.mark_completed(now))

                    result = StoreCredentialCreationResult(
                        credential_id=new_credential.id,
                        store_id=new_credential.store_id,
                        secret_key=secret_key,
                        created_at=new_credential.created_at,
                    )

        if invalid_confirmation or result is None:
            raise ValueError("Invalid or expired confirmation code")

        return result
