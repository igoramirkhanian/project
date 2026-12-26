from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from application.create_store_deletion_request_use_case import (
    CreateStoreDeletionRequestUseCase,
)
from domain.store import Store
from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus
from domain.store_status import StoreStatus

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


class FakeUnitOfWork:
    @property
    def connection(self):
        return None

    @contextmanager
    def transaction(self) -> Iterator[object]:
        yield object()


class FakeStoreRepository:
    def __init__(self, store):
        self.store = store

    def get_by_email(self, email):
        if self.store and self.store.email == email:
            return self.store
        return None

    def get_by_id(self, store_id):
        return self.store if self.store and self.store.id == store_id else None

    def save(self, store):
        self.store = store

    def update(self, store):
        self.store = store


class FakeDeletionRepository:
    def __init__(self):
        self.requests = {}

    def save(self, request):
        self.requests[request.operation_id] = request

    def get_by_operation_id(self, operation_id):
        return self.requests.get(operation_id)

    def get_pending_by_store_id(self, store_id):
        return next(
            (
                request
                for request in self.requests.values()
                if request.store_id == store_id
                and request.status == StoreDeletionStatus.PENDING
            ),
            None,
        )

    def get_confirmed_by_store_id(self, store_id):
        return next(
            (
                request
                for request in self.requests.values()
                if request.store_id == store_id
                and request.status == StoreDeletionStatus.CONFIRMED
            ),
            None,
        )

    def get_pending_by_email(self, email):
        return next(
            (
                request
                for request in self.requests.values()
                if request.email == email
                and request.status == StoreDeletionStatus.PENDING
            ),
            None,
        )

    def get_confirmed_by_email(self, email):
        return next(
            (
                request
                for request in self.requests.values()
                if request.email == email
                and request.status == StoreDeletionStatus.CONFIRMED
            ),
            None,
        )

    def get_completed_by_email(self, email):
        return next(
            (
                request
                for request in self.requests.values()
                if request.email == email
                and request.status == StoreDeletionStatus.COMPLETED
            ),
            None,
        )

    def update(self, request):
        self.requests[request.operation_id] = request


class FakeEmailOutboxRepository:
    def __init__(self, latest=None, count=0):
        self.latest = latest
        self.count = count

    def get_latest_created_at(self, recipient_email):
        return self.latest

    def count_created_since(self, recipient_email, since):
        return self.count


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, destination, code):
        self.sent.append((destination, code))


class FakeChallengeProvider:
    def generate(self):
        return "123456"

    def digest(self, value):
        return f"hash:{value}"


def make_store():
    return replace(
        Store.create(name="Asamba", email="owner@example.com"),
        status=StoreStatus.ACTIVE,
    )


def make_request(store, operation_id=None):
    return StoreDeletionRequest.create(
        operation_id=operation_id or uuid4(),
        store_id=store.id,
        email="owner@example.com",
        challenge_hash="hash:123456",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=30),
    )


def make_use_case(*, store=None, latest=None, count=0):
    deletion_repository = FakeDeletionRepository()
    notifier = FakeNotifier()

    use_case = CreateStoreDeletionRequestUseCase(
        deletion_request_repository=deletion_repository,
        store_repository=FakeStoreRepository(store),
        email_outbox_repository=FakeEmailOutboxRepository(latest, count),
        notifier=notifier,
        unit_of_work=FakeUnitOfWork(),
        challenge_provider=FakeChallengeProvider(),
        clock=lambda: NOW,
    )

    return use_case, deletion_repository, notifier


def execute(use_case, email="owner@example.com", operation_id=None):
    return use_case.execute(
        email=email,
        operation_id=operation_id or uuid4(),
    )


def test_creates_request_and_sends_confirmation():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)
    operation_id = uuid4()

    request = execute(use_case, operation_id=operation_id)

    assert request is not None
    assert request.operation_id == operation_id
    assert request.store_id == store.id
    assert request.email == "owner@example.com"
    assert request.challenge_hash == "hash:123456"
    assert request.challenge_hash != "123456"
    assert request.expires_at == NOW + timedelta(minutes=30)
    assert requests.get_by_operation_id(operation_id) == request
    assert notifier.sent == [("owner@example.com", "123456")]


def test_normalizes_email_before_lookup_and_notification():
    store = make_store()
    use_case, _, notifier = make_use_case(store=store)

    request = execute(use_case, email=" OWNER@EXAMPLE.COM ")

    assert request is not None
    assert request.email == "owner@example.com"
    assert notifier.sent == [("owner@example.com", "123456")]


def test_unknown_email_returns_none_without_notification():
    use_case, requests, notifier = make_use_case()

    assert execute(use_case, email="unknown@example.com") is None
    assert requests.requests == {}
    assert notifier.sent == []


def test_repeated_operation_is_idempotent():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)
    operation_id = uuid4()

    first = execute(use_case, operation_id=operation_id)
    second = execute(use_case, operation_id=operation_id)

    assert first is not None
    assert second == first
    assert len(requests.requests) == 1
    assert len(notifier.sent) == 1


def test_rejects_operation_id_with_different_email():
    store = make_store()
    use_case, _, notifier = make_use_case(store=store)
    operation_id = uuid4()

    assert execute(use_case, operation_id=operation_id) is not None

    result = execute(
        use_case,
        email="other@example.com",
        operation_id=operation_id,
    )

    assert result is None
    assert len(notifier.sent) == 1


def test_rejects_inactive_store():
    store = replace(make_store(), status=StoreStatus.BLOCKED)
    use_case, _, notifier = make_use_case(store=store)

    assert execute(use_case) is None
    assert notifier.sent == []


def test_rejects_when_another_request_is_pending():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)

    first = execute(use_case)

    assert first is not None
    assert execute(use_case) is None
    assert len(requests.requests) == 1
    assert len(notifier.sent) == 1


def test_rejects_when_cooldown_has_not_elapsed():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        latest=NOW - timedelta(seconds=30),
    )

    assert execute(use_case) is None
    assert notifier.sent == []


def test_rejects_when_hourly_limit_is_reached():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        count=5,
    )

    assert execute(use_case) is None
    assert notifier.sent == []


def test_rejects_empty_email():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)

    assert execute(use_case, email="   ") is None
    assert requests.requests == {}
    assert notifier.sent == []


def test_expires_old_pending_request_and_creates_new_request():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)

    old_request = execute(use_case)
    assert old_request is not None

    use_case.clock = lambda: old_request.expires_at
    new_operation_id = uuid4()

    new_request = execute(use_case, operation_id=new_operation_id)

    assert new_request is not None
    assert new_request.operation_id == new_operation_id
    assert new_request.status == StoreDeletionStatus.PENDING

    expired = requests.get_by_operation_id(old_request.operation_id)
    assert expired is not None
    assert expired.status == StoreDeletionStatus.EXPIRED
    assert len(notifier.sent) == 2


def test_repeated_expired_operation_is_marked_expired_and_rejected():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)
    operation_id = uuid4()

    request = execute(use_case, operation_id=operation_id)
    assert request is not None

    use_case.clock = lambda: request.expires_at

    assert execute(use_case, operation_id=operation_id) is None

    expired = requests.get_by_operation_id(operation_id)
    assert expired is not None
    assert expired.status == StoreDeletionStatus.EXPIRED
    assert len(notifier.sent) == 1


def test_rejects_when_deletion_is_already_confirmed():
    store = make_store()
    use_case, requests, notifier = make_use_case(store=store)

    confirmed = make_request(store).mark_confirmed(NOW)
    requests.save(confirmed)

    assert execute(use_case) is None
    assert len(requests.requests) == 1
    assert notifier.sent == []


def test_default_clock_returns_utc_datetime():
    from application.create_store_deletion_request_use_case import _utc_now

    result = _utc_now()

    assert isinstance(result, datetime)
    assert result.tzinfo == UTC
