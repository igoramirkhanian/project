import hmac
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.credential_rotation_repository import (
    CredentialRotationRepository,
)
from application.store_credential_repository import StoreCredentialRepository
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.credential_rotation_status import CredentialRotationStatus
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus

MAX_FAILED_ATTEMPTS = 5


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ConfirmCredentialRotationUseCase:
    def __init__(
        self,
        rotation_repository: CredentialRotationRepository,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.rotation_repository = rotation_repository
        self.store_repository = store_repository
        self.credential_repository = credential_repository
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

    def execute(
        self,
        operation_id: UUID,
        code: str,
    ) -> StoreCredential:
        if not code or not code.strip():
            raise ValueError("Invalid confirmation code")

        now = self.clock()
        invalid_confirmation = False
        result = None

        with self.unit_of_work.transaction():
            request = self.rotation_repository.get_by_operation_id(operation_id)

            if request is None:
                invalid_confirmation = True

            elif request.status == CredentialRotationStatus.COMPLETED:
                if not hmac.compare_digest(
                    request.challenge_hash,
                    self.challenge_provider.digest(code),
                ):
                    invalid_confirmation = True
                else:
                    credential = self.credential_repository.get_by_key_hash(
                        request.new_key_hash
                    )
                    if credential is not None and credential.is_active:
                        result = credential
                    else:
                        invalid_confirmation = True

            elif request.status != CredentialRotationStatus.PENDING:
                invalid_confirmation = True

            elif now >= request.expires_at:
                self.rotation_repository.update(request.mark_expired(now))
                invalid_confirmation = True

            elif not hmac.compare_digest(
                request.challenge_hash,
                self.challenge_provider.digest(code),
            ):
                self.rotation_repository.update(
                    request.record_failed_attempt(MAX_FAILED_ATTEMPTS)
                )
                invalid_confirmation = True

            else:
                store = self.store_repository.get_by_id(request.store_id)

                credentials = self.credential_repository.get_by_store_id(
                    request.store_id
                )
                active_credentials = [
                    credential for credential in credentials if credential.is_active
                ]

                if (
                    store is None
                    or store.status != StoreStatus.ACTIVE
                    or len(active_credentials) != 1
                    or active_credentials[0].key_hash == request.new_key_hash
                ):
                    invalid_confirmation = True
                else:
                    old_credential = active_credentials[0]

                    self.credential_repository.update(
                        StoreCredential(
                            id=old_credential.id,
                            store_id=old_credential.store_id,
                            key_hash=old_credential.key_hash,
                            created_at=old_credential.created_at,
                            revoked_at=now,
                        )
                    )

                    new_credential = StoreCredential.create(
                        store_id=request.store_id,
                        key_hash=request.new_key_hash,
                    )

                    self.credential_repository.save(new_credential)
                    self.rotation_repository.update(request.mark_completed(now))
                    result = new_credential

        if invalid_confirmation or result is None:
            raise ValueError("Invalid or expired confirmation code")

        return result
