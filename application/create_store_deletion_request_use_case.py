from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.confirmation_notifier import ConfirmationNotifier
from application.email_outbox_rate_limit_reader import EmailOutboxRateLimitReader
from application.store_deletion_request_repository import (
    StoreDeletionRequestRepository,
)
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus
from domain.store_status import StoreStatus

CHALLENGE_TTL = timedelta(minutes=30)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_NOTIFICATIONS_PER_HOUR = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CreateStoreDeletionRequestUseCase:
    def __init__(
        self,
        deletion_request_repository: StoreDeletionRequestRepository,
        store_repository: StoreRepository,
        email_outbox_repository: EmailOutboxRateLimitReader,
        notifier: ConfirmationNotifier,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.deletion_request_repository = deletion_request_repository
        self.store_repository = store_repository
        self.email_outbox_repository = email_outbox_repository
        self.notifier = notifier
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

    def execute(
        self,
        email: str,
        operation_id: UUID,
    ) -> StoreDeletionRequest | None:
        normalized_email = email.strip().lower()

        if not normalized_email:
            return None

        now = self.clock()

        with self.unit_of_work.transaction():
            existing = self.deletion_request_repository.get_by_operation_id(
                operation_id
            )

            if existing is not None:
                if existing.email != normalized_email:
                    return None

                if (
                    existing.status == StoreDeletionStatus.PENDING
                    and now >= existing.expires_at
                ):
                    self.deletion_request_repository.update(existing.mark_expired(now))
                    return None

                return existing

            store = self.store_repository.get_by_email(normalized_email)

            if store is None or store.email is None:
                return None

            if store.status != StoreStatus.ACTIVE:
                return None

            pending = self.deletion_request_repository.get_pending_by_store_id(store.id)

            if pending is not None:
                if now >= pending.expires_at:
                    self.deletion_request_repository.update(pending.mark_expired(now))
                else:
                    return None

            confirmed = self.deletion_request_repository.get_confirmed_by_store_id(
                store.id
            )

            if confirmed is not None:
                return None

            latest_created_at = self.email_outbox_repository.get_latest_created_at(
                normalized_email
            )

            if (
                latest_created_at is not None
                and now - latest_created_at < RESEND_COOLDOWN
            ):
                return None

            created_since = self.email_outbox_repository.count_created_since(
                normalized_email,
                now - RATE_LIMIT_WINDOW,
            )

            if created_since >= MAX_NOTIFICATIONS_PER_HOUR:
                return None

            code = self.challenge_provider.generate()
            challenge_hash = self.challenge_provider.digest(code)

            request = StoreDeletionRequest.create(
                operation_id=operation_id,
                store_id=store.id,
                email=normalized_email,
                challenge_hash=challenge_hash,
                created_at=now,
                expires_at=now + CHALLENGE_TTL,
            )

            self.deletion_request_repository.save(request)
            self.notifier.send(normalized_email, code)

        return request
