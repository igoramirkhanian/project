import hmac
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from application.store_credential_creation_result import (
    StoreCredentialCreationResult,
)
from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.store_repository import StoreRepository
from application.unit_of_work import UnitOfWork
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest
from domain.store_status import StoreStatus


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class ConfirmedStoreRegistration:
    request: StoreRegistrationRequest
    store: Store
    credential: StoreCredentialCreationResult


class ConfirmStoreRegistrationUseCase:
    def __init__(
        self,
        registration_repository: StoreRegistrationRequestRepository,
        store_repository: StoreRepository,
        credential_use_case: CreateStoreCredentialUseCase,
        unit_of_work: UnitOfWork,
        challenge_provider: ConfirmationChallengeProvider,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.registration_repository = registration_repository
        self.store_repository = store_repository
        self.credential_use_case = credential_use_case
        self.unit_of_work = unit_of_work
        self.challenge_provider = challenge_provider
        self.clock = clock

    def execute(
        self,
        email: str,
        code: str,
    ) -> ConfirmedStoreRegistration:
        normalized_email = email.strip().lower()

        if not normalized_email or not code or not code.strip():
            raise ValueError("Invalid confirmation code")

        code_hash = self.challenge_provider.digest(code)
        now = self.clock()
        invalid_confirmation = False
        confirmed_registration = None

        with self.unit_of_work.transaction():
            request = self.registration_repository.get_pending_by_email(
                normalized_email
            )

            if request is None or not request.can_be_confirmed(now):
                invalid_confirmation = True
            elif not hmac.compare_digest(request.token_hash, code_hash):
                updated_request = request.register_failed_attempt()
                self.registration_repository.update(updated_request)
                invalid_confirmation = True
            elif self.store_repository.get_by_email(normalized_email) is not None:
                raise ValueError("Store with this email already exists")
            else:
                store = replace(
                    Store.create(
                        name=request.name,
                        email=request.email,
                        phone=request.phone,
                    ),
                    status=StoreStatus.ACTIVE,
                )

                self.store_repository.save(store)

                credential = self.credential_use_case.execute(store.id)

                verified_request = request.mark_verified(
                    store_id=store.id,
                    now=now,
                )

                if verified_request is request:
                    raise ValueError("Registration request cannot be confirmed")

                self.registration_repository.update(verified_request)

                confirmed_registration = ConfirmedStoreRegistration(
                    request=verified_request,
                    store=store,
                    credential=credential,
                )

        if invalid_confirmation:
            raise ValueError("Invalid or expired confirmation code")

        if confirmed_registration is None:
            raise ValueError("Registration request cannot be confirmed")

        return confirmed_registration
