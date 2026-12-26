from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.confirmation_notifier import ConfirmationNotifier
from application.credential_rotation_repository import (
    CredentialRotationRepository,
)
from application.email_outbox_repository import EmailOutboxRepository
from application.store_credential_repository import StoreCredentialRepository
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.credential_rotation_request import CredentialRotationRequest
from domain.credential_rotation_status import CredentialRotationStatus
from domain.store_status import StoreStatus

CHALLENGE_TTL = timedelta(minutes=30)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_NOTIFICATIONS_PER_HOUR = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CreateCredentialRotationRequestUseCase:
    def __init__(
        self,
        rotation_repository: CredentialRotationRepository,
        store_repository: StoreRepository,
        credential_repository: StoreCredentialRepository,
        email_outbox_repository: EmailOutboxRepository,
        notifier: ConfirmationNotifier,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.rotation_repository = rotation_repository
        self.store_repository = store_repository
        self.credential_repository = credential_repository
        self.email_outbox_repository = email_outbox_repository
        self.notifier = notifier
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

    def execute(
        self,
        store_id: UUID,
        operation_id: UUID,
        new_key_hash: str,
    ) -> CredentialRotationRequest | None:
        if not new_key_hash:
            return None

        now = self.clock()

        with self.unit_of_work.transaction():
            existing = self.rotation_repository.get_by_operation_id(operation_id)

            if existing is not None:
                if (
                    existing.store_id != store_id
                    or existing.new_key_hash != new_key_hash
                ):
                    return None

                if (
                    existing.status == CredentialRotationStatus.PENDING
                    and now >= existing.expires_at
                ):
                    self.rotation_repository.update(existing.mark_expired(now))
                    return None

                return existing

            store = self.store_repository.get_by_id(store_id)

            if store is None or store.status != StoreStatus.ACTIVE or not store.email:
                return None

            credentials = self.credential_repository.get_by_store_id(store_id)
            active_credentials = [
                credential for credential in credentials if credential.is_active
            ]

            if len(active_credentials) != 1:
                return None

            pending = self.rotation_repository.get_pending_by_store_id(store_id)

            if pending is not None:
                if now >= pending.expires_at:
                    self.rotation_repository.update(pending.mark_expired(now))
                else:
                    return None

            latest_created_at = self.email_outbox_repository.get_latest_created_at(
                store.email
            )

            if (
                latest_created_at is not None
                and now - latest_created_at < RESEND_COOLDOWN
            ):
                return None

            created_since = self.email_outbox_repository.count_created_since(
                store.email,
                now - RATE_LIMIT_WINDOW,
            )

            if created_since >= MAX_NOTIFICATIONS_PER_HOUR:
                return None

            code = self.challenge_provider.generate()
            challenge_hash = self.challenge_provider.digest(code)

            request = CredentialRotationRequest.create(
                operation_id=operation_id,
                store_id=store_id,
                new_key_hash=new_key_hash,
                challenge_hash=challenge_hash,
                created_at=now,
                expires_at=now + CHALLENGE_TTL,
            )

            self.rotation_repository.save(request)
            self.notifier.send(store.email, code)

        return request
