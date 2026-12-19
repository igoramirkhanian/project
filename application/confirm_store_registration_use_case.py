import hashlib
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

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
        clock: Callable[[], datetime] = _utc_now,
    ):
        self.registration_repository = registration_repository
        self.store_repository = store_repository
        self.credential_use_case = credential_use_case
        self.unit_of_work = unit_of_work
        self.clock = clock

    def execute(self, token: str) -> ConfirmedStoreRegistration:
        if not token or not token.strip():
            raise ValueError("Invalid confirmation token")

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = self.clock()

        with self.unit_of_work.transaction():
            request = self.registration_repository.get_by_token_hash(token_hash)

            if request is None or not request.can_be_confirmed(now):
                raise ValueError("Invalid or expired confirmation token")

            if self.store_repository.get_by_email(request.email) is not None:
                raise ValueError("Store with this email already exists")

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

        return ConfirmedStoreRegistration(
            request=verified_request,
            store=store,
            credential=credential,
        )
