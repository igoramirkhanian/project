import hmac
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.store_deletion_request_repository import (
    StoreDeletionRequestRepository,
)
from application.unit_of_work import UnitOfWork
from domain.store_deletion_status import StoreDeletionStatus


class StoreDeletionExecutor(Protocol):
    def execute(self, store_id: UUID) -> bool: ...


class ConfirmStoreDeletionUseCase:
    MAX_FAILED_ATTEMPTS = 5

    def __init__(
        self,
        deletion_request_repository: StoreDeletionRequestRepository,
        delete_store_use_case: StoreDeletionExecutor,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.deletion_request_repository = deletion_request_repository
        self.delete_store_use_case = delete_store_use_case
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock or (lambda: datetime.now(UTC))

    def execute(self, operation_id: UUID, code: str) -> bool:
        if not code or not code.strip():
            raise ValueError("Invalid or expired confirmation code")

        now = self.clock()
        invalid_confirmation = False
        store_id: UUID | None = None
        already_completed = False

        with self.unit_of_work.transaction():
            request = self.deletion_request_repository.get_by_operation_id(operation_id)

            if request is None:
                invalid_confirmation = True

            elif not hmac.compare_digest(
                request.challenge_hash,
                self.challenge_provider.digest(code),
            ):
                if request.status == StoreDeletionStatus.PENDING:
                    self.deletion_request_repository.update(
                        request.record_failed_attempt(self.MAX_FAILED_ATTEMPTS)
                    )
                invalid_confirmation = True

            elif request.status == StoreDeletionStatus.COMPLETED:
                already_completed = True

            elif request.status == StoreDeletionStatus.PENDING:
                if now >= request.expires_at:
                    self.deletion_request_repository.update(request.mark_expired(now))
                    invalid_confirmation = True
                else:
                    self.deletion_request_repository.update(request.mark_confirmed(now))
                    store_id = request.store_id

            elif request.status == StoreDeletionStatus.CONFIRMED:
                store_id = request.store_id

            else:
                invalid_confirmation = True

        if invalid_confirmation:
            raise ValueError("Invalid or expired confirmation code")

        if already_completed:
            return True

        if store_id is None:
            raise ValueError("Invalid or expired confirmation code")

        try:
            self.delete_store_use_case.execute(store_id)
        except ValueError as error:
            if str(error) != "Store not found":
                raise

        with self.unit_of_work.transaction():
            request = self.deletion_request_repository.get_by_operation_id(operation_id)

            if request is None:
                raise RuntimeError("Store deletion request was not found")

            if request.status == StoreDeletionStatus.CONFIRMED:
                self.deletion_request_repository.update(request.mark_completed())
            elif request.status != StoreDeletionStatus.COMPLETED:
                raise RuntimeError("Store deletion request has an unexpected status")

        return True
