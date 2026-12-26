from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.confirmation_notifier import ConfirmationNotifier
from application.credential_recovery_repository import (
    CredentialRecoveryRepository,
)
from application.email_outbox_rate_limit_reader import EmailOutboxRateLimitReader
from application.store_credential_repository import StoreCredentialRepository
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.credential_recovery_request import CredentialRecoveryRequest
from domain.credential_recovery_status import CredentialRecoveryStatus
from domain.store_status import StoreStatus

CHALLENGE_TTL = timedelta(minutes=30)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_NOTIFICATIONS_PER_HOUR = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CreateCredentialRecoveryRequestUseCase:
    def __init__(
        self,
        recovery_repository: CredentialRecoveryRepository,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
        email_outbox_repository: EmailOutboxRateLimitReader,
        notifier: ConfirmationNotifier,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.recovery_repository = recovery_repository
        self.store_repository = store_repository
        self.credential_repository = credential_repository
        self.email_outbox_repository = email_outbox_repository
        self.notifier = notifier
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

    def execute(
        self,
        email: str,
        operation_id: UUID,
    ) -> CredentialRecoveryRequest | None:
        normalized_email = email.strip().lower()

        if not normalized_email:
            return None

        now = self.clock()

        with self.unit_of_work.transaction():
            store = self.store_repository.get_by_email(normalized_email)

            if store is None or store.email is None:
                return None

            existing = self.recovery_repository.get_by_operation_id(operation_id)

            if existing is not None:
                if existing.store_id != store.id:
                    return None

                if (
                    existing.status == CredentialRecoveryStatus.PENDING
                    and now >= existing.expires_at
                ):
                    self.recovery_repository.update(existing.mark_expired(now))
                    return None

                return existing

            if store.status != StoreStatus.ACTIVE:
                return None

            credentials = self.credential_repository.get_by_store_id(store.id)
            active_credentials = [
                credential for credential in credentials if credential.is_active
            ]

            if len(active_credentials) != 1:
                return None

            pending = self.recovery_repository.get_pending_by_store_id(store.id)

            if pending is not None:
                if now >= pending.expires_at:
                    self.recovery_repository.update(pending.mark_expired(now))
                else:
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

            request = CredentialRecoveryRequest.create(
                operation_id=operation_id,
                store_id=store.id,
                challenge_hash=challenge_hash,
                created_at=now,
                expires_at=now + CHALLENGE_TTL,
            )

            self.recovery_repository.save(request)
            self.notifier.send(normalized_email, code)

        return request
