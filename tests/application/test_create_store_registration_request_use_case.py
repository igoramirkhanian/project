import hashlib
from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.create_store_registration_request_use_case import (
    CreateStoreRegistrationRequestUseCase,
)
from domain.store import Store
from domain.store_registration_request import StoreRegistrationRequest


class FakeRegistrationRepository:
    def __init__(self):
        self.requests: list[StoreRegistrationRequest] = []

    def save(self, request: StoreRegistrationRequest) -> None:
        self.requests.append(request)

    def get_by_id(self, request_id: UUID):
        return next(
            (item for item in self.requests if item.id == request_id),
            None,
        )

    def get_pending_by_email(self, email: str):
        return next(
            (
                item
                for item in self.requests
                if item.email == email and item.status.value == "pending"
            ),
            None,
        )

    def get_by_token_hash(self, token_hash: str):
        return next(
            (item for item in self.requests if item.token_hash == token_hash),
            None,
        )

    def update(self, request: StoreRegistrationRequest) -> None:
        for index, existing in enumerate(self.requests):
            if existing.id == request.id:
                self.requests[index] = request
                return


class FakeStoreRepository:
    def __init__(self):
        self.stores: list[Store] = []

    def save(self, store: Store) -> None:
        self.stores.append(store)

    def get_by_id(self, store_id: UUID) -> Store | None:
        return next(
            (store for store in self.stores if store.id == store_id),
            None,
        )

    def get_by_email(self, email: str):
        return next(
            (store for store in self.stores if store.email == email),
            None,
        )

    def update(self, store: Store) -> None:
        for index, existing in enumerate(self.stores):
            if existing.id == store.id:
                self.stores[index] = store
                return


def test_create_registration_request():
    registration_repository = FakeRegistrationRepository()
    store_repository = FakeStoreRepository()

    now = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    token = "test-secret-token"

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        clock=lambda: now,
        token_generator=lambda _: token,
    )

    result = use_case.execute(
        name="Example Store",
        email="  STORE@EXAMPLE.COM ",
        phone="+123456789",
    )

    assert result is not None
    assert result.token == token

    request = result.request

    assert isinstance(request.id, UUID)
    assert request.name == "Example Store"
    assert request.email == "store@example.com"
    assert request.phone == "+123456789"
    assert request.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert request.token_hash != token
    assert request.token_expires_at == now + timedelta(minutes=30)
    assert request.expires_at == now + timedelta(hours=24)
    assert registration_repository.requests == [request]


def test_does_not_create_request_for_existing_store_email():
    registration_repository = FakeRegistrationRepository()
    store_repository = FakeStoreRepository()

    store_repository.stores.append(
        Store.create(
            name="Existing Store",
            email="store@example.com",
        )
    )

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        token_generator=lambda _: "unused-token",
    )

    result = use_case.execute(
        name="Another Store",
        email="STORE@example.com",
    )

    assert result is None
    assert registration_repository.requests == []


def test_does_not_create_duplicate_pending_request():
    registration_repository = FakeRegistrationRepository()
    store_repository = FakeStoreRepository()

    existing_request = StoreRegistrationRequest.create(
        name="Existing Store",
        email="store@example.com",
        phone=None,
        token_hash="existing-hash",
        token_expires_at=datetime.now(UTC) + timedelta(minutes=30),
        expires_at=datetime.now(UTC) + timedelta(hours=24),
    )
    registration_repository.save(existing_request)

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        token_generator=lambda _: "unused-token",
    )

    result = use_case.execute(
        name="Another Store",
        email=" STORE@EXAMPLE.COM ",
    )

    assert result is None
    assert registration_repository.requests == [existing_request]


def test_token_is_generated_with_32_bytes_entropy():
    registration_repository = FakeRegistrationRepository()
    store_repository = FakeStoreRepository()
    received_sizes: list[int] = []

    def token_generator(size: int) -> str:
        received_sizes.append(size)
        return "generated-token"

    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=registration_repository,
        store_repository=store_repository,
        token_generator=token_generator,
    )

    result = use_case.execute(
        name="Example Store",
        email="store@example.com",
    )

    assert result is not None
    assert received_sizes == [32]


def test_default_clock_returns_utc_aware_registration_dates():
    use_case = CreateStoreRegistrationRequestUseCase(
        registration_repository=FakeRegistrationRepository(),
        store_repository=FakeStoreRepository(),
        token_generator=lambda _: "test-secret-token",
    )

    result = use_case.execute(
        name="Example Store",
        email="store@example.com",
    )

    assert result is not None
    assert result.request.token_expires_at.tzinfo is UTC
    assert result.request.expires_at.tzinfo is UTC
