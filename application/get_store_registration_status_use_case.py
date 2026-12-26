from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class StoreRegistrationStatusResult:
    status: str


class GetStoreRegistrationStatusUseCase:
    def __init__(
        self,
        registration_repository: StoreRegistrationRequestRepository,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.registration_repository = registration_repository
        self.clock = clock

    def execute(self, request_id: UUID) -> StoreRegistrationStatusResult:
        request = self.registration_repository.get_by_id(request_id)

        if request is None:
            return StoreRegistrationStatusResult("not_found")

        updated_request = request.mark_expired(self.clock())

        if updated_request != request:
            self.registration_repository.update(updated_request)

        return StoreRegistrationStatusResult(updated_request.status.value)
