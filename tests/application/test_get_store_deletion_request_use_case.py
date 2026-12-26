from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from application.get_store_deletion_request_use_case import (
    GetStoreDeletionRequestUseCase,
)
from domain.store import Store
from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus
from domain.store_status import StoreStatus

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


class FakeStoreRepository:
    def __init__(self, store=None):
        self.store = store
        self.looked_up_emails = []

    def get_by_email(self, email):
        self.looked_up_emails.append(email)
        if self.store and self.store.email == email:
            return self.store
        return None

    def save(self, store: Store) -> None:
        self.store = store

    def get_by_id(self, store_id: UUID) -> Store | None:
        if self.store and self.store.id == store_id:
            return self.store
        return None

    def update(self, store: Store) -> None:
        self.store = store


class FakeDeletionRequestRepository:
    def __init__(self):
        self.pending_by_store_id = {}
        self.confirmed_by_store_id = {}
        self.pending_by_email = {}
        self.confirmed_by_email = {}
        self.completed_by_email = {}

    def save(self, request: StoreDeletionRequest) -> None:
        self.pending_by_store_id[request.store_id] = request

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> StoreDeletionRequest | None:
        for requests in (
            self.pending_by_store_id,
            self.confirmed_by_store_id,
            self.pending_by_email,
            self.confirmed_by_email,
        ):
            for request in requests.values():
                if request.operation_id == operation_id:
                    return request
        return None

    def get_pending_by_store_id(self, store_id):
        return self.pending_by_store_id.get(store_id)

    def get_confirmed_by_store_id(self, store_id):
        return self.confirmed_by_store_id.get(store_id)

    def get_pending_by_email(self, email):
        return self.pending_by_email.get(email)

    def get_confirmed_by_email(self, email):
        return self.confirmed_by_email.get(email)

    def get_completed_by_email(self, email):
        return self.completed_by_email.get(email)

    def update(self, request: StoreDeletionRequest) -> None:
        if request.status == StoreDeletionStatus.CONFIRMED:
            self.confirmed_by_store_id[request.store_id] = request
        else:
            self.pending_by_store_id[request.store_id] = request


def make_store():
    return replace(
        Store.create(name="Asamba", email="owner@example.com"),
        status=StoreStatus.ACTIVE,
    )


def make_request(store_id=None, email="owner@example.com"):
    return StoreDeletionRequest.create(
        operation_id=uuid4(),
        store_id=store_id or uuid4(),
        email=email,
        challenge_hash="hash:123456",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=30),
    )


def make_use_case(store=None):
    store_repository = FakeStoreRepository(store)
    deletion_repository = FakeDeletionRequestRepository()
    use_case = GetStoreDeletionRequestUseCase(
        deletion_request_repository=deletion_repository,
        store_repository=store_repository,
    )
    return use_case, store_repository, deletion_repository


def test_returns_pending_request_for_existing_store():
    store = make_store()
    request = make_request(store.id)
    use_case, _, repository = make_use_case(store)
    repository.pending_by_store_id[store.id] = request

    assert use_case.execute("owner@example.com") == request


def test_returns_confirmed_request_when_no_pending_for_existing_store():
    store = make_store()
    request = make_request(store.id).mark_confirmed(NOW)
    use_case, _, repository = make_use_case(store)
    repository.confirmed_by_store_id[store.id] = request

    assert use_case.execute("owner@example.com") == request


def test_pending_request_has_priority_over_confirmed_for_existing_store():
    store = make_store()
    pending = make_request(store.id)
    confirmed = make_request(store.id).mark_confirmed(NOW)
    use_case, _, repository = make_use_case(store)
    repository.pending_by_store_id[store.id] = pending
    repository.confirmed_by_store_id[store.id] = confirmed

    assert use_case.execute("owner@example.com") == pending


def test_returns_confirmed_request_by_email_when_store_is_missing():
    request = make_request().mark_confirmed(NOW)
    use_case, _, repository = make_use_case()
    repository.confirmed_by_email["owner@example.com"] = request

    assert use_case.execute("owner@example.com") == request


def test_returns_pending_request_by_email_when_store_and_confirmed_are_missing():
    request = make_request()
    use_case, _, repository = make_use_case()
    repository.pending_by_email["owner@example.com"] = request

    assert use_case.execute("owner@example.com") == request


def test_confirmed_request_has_priority_over_pending_when_store_is_missing():
    pending = make_request()
    confirmed = make_request().mark_confirmed(NOW)
    use_case, _, repository = make_use_case()
    repository.pending_by_email["owner@example.com"] = pending
    repository.confirmed_by_email["owner@example.com"] = confirmed

    assert use_case.execute("owner@example.com") == confirmed


def test_normalizes_email_before_lookup():
    store = make_store()
    request = make_request(store.id)
    use_case, store_repository, repository = make_use_case(store)
    repository.pending_by_store_id[store.id] = request

    assert use_case.execute(" OWNER@EXAMPLE.COM ") == request
    assert store_repository.looked_up_emails == ["owner@example.com"]


def test_returns_none_for_unknown_email():
    use_case, _, repository = make_use_case()

    assert use_case.execute("unknown@example.com") is None
    assert repository.pending_by_email == {}
    assert repository.confirmed_by_email == {}


def test_returns_none_for_empty_email_without_repository_lookup():
    use_case, store_repository, repository = make_use_case()

    assert use_case.execute("   ") is None
    assert store_repository.looked_up_emails == []
    assert repository.pending_by_email == {}
    assert repository.confirmed_by_email == {}


def test_returns_completed_request_when_store_is_missing():
    request = make_request()
    request = request.mark_confirmed(NOW).mark_completed()
    use_case, _, repository = make_use_case()
    repository.completed_by_email = {"owner@example.com": request}

    assert use_case.execute("owner@example.com") == request


def test_confirmed_request_has_priority_over_completed_when_store_is_missing():
    confirmed = make_request().mark_confirmed(NOW)
    completed = make_request()
    completed = completed.mark_confirmed(NOW).mark_completed()
    use_case, _, repository = make_use_case()
    repository.confirmed_by_email["owner@example.com"] = confirmed
    repository.completed_by_email = {"owner@example.com": completed}

    assert use_case.execute("owner@example.com") == confirmed
