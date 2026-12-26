from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from application.get_store_registration_status_use_case import (
    GetStoreRegistrationStatusUseCase,
)
from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from domain.registration_status import RegistrationStatus
from domain.store_registration_request import StoreRegistrationRequest


class FakeRegistrationRepository(StoreRegistrationRequestRepository):
    def __init__(
        self,
        request: StoreRegistrationRequest | None = None,
    ) -> None:
        self.request = request
        self.updated: list[StoreRegistrationRequest] = []

    def save(self, request: StoreRegistrationRequest) -> None:
        self.request = request

    def get_by_id(
        self,
        request_id: UUID,
    ) -> StoreRegistrationRequest | None:
        if self.request is None or self.request.id != request_id:
            return None
        return self.request

    def get_pending_by_email(
        self,
        email: str,
    ) -> StoreRegistrationRequest | None:
        return None

    def get_by_token_hash(
        self,
        token_hash: str,
    ) -> StoreRegistrationRequest | None:
        return None

    def update(self, request: StoreRegistrationRequest) -> None:
        self.request = request
        self.updated.append(request)


def make_request(
    *,
    status=RegistrationStatus.PENDING,
    expires_at=None,
):
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    return StoreRegistrationRequest(
        id=uuid4(),
        name="Test Store",
        email="test@example.com",
        token_hash="test-hash",
        token_expires_at=now + timedelta(minutes=30),
        expires_at=expires_at or now + timedelta(hours=24),
        status=status,
        created_at=now,
    )


def test_returns_not_found_for_unknown_request():
    repository = FakeRegistrationRepository()
    use_case = GetStoreRegistrationStatusUseCase(repository)

    result = use_case.execute(uuid4())

    assert result.status == "not_found"
    assert repository.updated == []


def test_returns_pending_before_request_expiration():
    request = make_request()
    repository = FakeRegistrationRepository(request)
    now = datetime(2026, 12, 21, 13, 0, tzinfo=UTC)
    use_case = GetStoreRegistrationStatusUseCase(
        repository,
        clock=lambda: now,
    )

    result = use_case.execute(request.id)

    assert result.status == "pending"
    assert repository.updated == []


def test_marks_request_expired_after_request_expiration():
    now = datetime(2026, 12, 22, 13, 0, tzinfo=UTC)
    request = make_request()
    repository = FakeRegistrationRepository(request)
    use_case = GetStoreRegistrationStatusUseCase(
        repository,
        clock=lambda: now,
    )

    result = use_case.execute(request.id)

    assert result.status == "expired"
    assert repository.request is not None
    assert repository.request.status == RegistrationStatus.EXPIRED
    assert len(repository.updated) == 1


def test_returns_verified_without_changing_request():
    request = make_request(status=RegistrationStatus.VERIFIED)
    repository = FakeRegistrationRepository(request)
    use_case = GetStoreRegistrationStatusUseCase(repository)

    result = use_case.execute(request.id)

    assert result.status == "verified"
    assert repository.updated == []


def test_returns_already_expired_without_updating_again():
    request = make_request(status=RegistrationStatus.EXPIRED)
    repository = FakeRegistrationRepository(request)
    use_case = GetStoreRegistrationStatusUseCase(repository)

    result = use_case.execute(request.id)

    assert result.status == "expired"
    assert repository.updated == []
