from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from application.create_credential_rotation_request_use_case import (
    CreateCredentialRotationRequestUseCase,
)
from domain.credential_rotation_status import CredentialRotationStatus
from domain.store import Store
from domain.store_credential import StoreCredential
from domain.store_status import StoreStatus

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)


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

    def save(self, store):
        self.store = store

    def get_by_id(self, store_id):
        return self.store if self.store and self.store.id == store_id else None

    def get_by_email(self, email):
        return self.store if self.store and self.store.email == email else None

    def update(self, store):
        self.store = store


class FakeCredentialRepository:
    def __init__(self, credentials):
        self.credentials = credentials

    def save(self, credential):
        self.credentials.append(credential)

    def get_by_id(self, credential_id):
        return next(
            (item for item in self.credentials if item.id == credential_id),
            None,
        )

    def get_by_key_hash(self, key_hash):
        return next(
            (item for item in self.credentials if item.key_hash == key_hash),
            None,
        )

    def get_by_store_id(self, store_id):
        return [
            credential
            for credential in self.credentials
            if credential.store_id == store_id
        ]

    def update(self, credential):
        self.credentials = [
            credential if item.id == credential.id else item
            for item in self.credentials
        ]


class FakeRotationRepository:
    def __init__(self):
        self.requests = {}

    def save(self, request):
        self.requests[request.operation_id] = request

    def get_by_operation_id(self, operation_id):
        return self.requests.get(operation_id)

    def get_pending_by_store_id(self, store_id):
        for request in self.requests.values():
            if (
                request.store_id == store_id
                and request.status == CredentialRotationStatus.PENDING
            ):
                return request
        return None

    def update(self, request):
        self.requests[request.operation_id] = request


class FakeEmailOutboxRepository:
    def __init__(self, latest=None, count=0):
        self.latest = latest
        self.count = count

    def save(self, message):
        pass

    def get_by_id(self, message_id):
        return None

    def get_due(self, now, limit):
        return []

    def claim_due(self, now, limit):
        return []

    def get_stale_processing(self, now, limit):
        return []

    def update(self, message, expected_claimed_at, expected_attempts):
        pass

    def count_sent_since(self, recipient_email, since):
        return 0

    def get_latest_sent_at(self, recipient_email):
        return None

    def count_created_since(self, recipient_email, since):
        return self.count

    def get_latest_created_at(self, recipient_email):
        return self.latest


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


def make_use_case(
    *,
    store=None,
    credentials=None,
    latest=None,
    count=0,
):
    rotation_repository = FakeRotationRepository()
    notifier = FakeNotifier()

    use_case = CreateCredentialRotationRequestUseCase(
        rotation_repository=rotation_repository,
        store_repository=FakeStoreRepository(store),
        credential_repository=FakeCredentialRepository(credentials or []),
        email_outbox_repository=FakeEmailOutboxRepository(latest, count),
        notifier=notifier,
        unit_of_work=FakeUnitOfWork(),
        challenge_provider=FakeChallengeProvider(),
        clock=lambda: NOW,
    )

    return use_case, rotation_repository, notifier


def make_store():
    return replace(
        Store.create(name="Asamba", email="owner@example.com"),
        status=StoreStatus.ACTIVE,
    )


def make_credential(store):
    return StoreCredential.create(
        store_id=store.id,
        key_hash="old-key-hash",
    )


def execute(use_case, store, operation_id=None, key_hash="new-key-hash"):
    return use_case.execute(
        store_id=store.id,
        operation_id=operation_id or uuid4(),
        new_key_hash=key_hash,
    )


def test_creates_request_and_sends_confirmation():
    store = make_store()
    use_case, rotations, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    operation_id = uuid4()

    request = execute(use_case, store, operation_id)

    assert request is not None
    assert request.operation_id == operation_id
    assert request.store_id == store.id
    assert request.new_key_hash == "new-key-hash"
    assert request.challenge_hash == "hash:123456"
    assert request.expires_at == NOW + timedelta(minutes=30)
    assert rotations.get_by_operation_id(operation_id) == request
    assert notifier.sent == [("owner@example.com", "123456")]


def test_repeated_operation_is_idempotent():
    store = make_store()
    use_case, rotations, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    operation_id = uuid4()

    first = execute(use_case, store, operation_id)
    second = execute(use_case, store, operation_id)

    assert second == first
    assert len(rotations.requests) == 1
    assert len(notifier.sent) == 1


def test_rejects_operation_id_with_different_key_hash():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    operation_id = uuid4()

    assert execute(use_case, store, operation_id) is not None
    assert (
        execute(
            use_case,
            store,
            operation_id,
            key_hash="different-hash",
        )
        is None
    )
    assert len(notifier.sent) == 1


def test_rejects_missing_store():
    use_case, _, notifier = make_use_case()

    assert use_case.execute(uuid4(), uuid4(), "new-hash") is None
    assert notifier.sent == []


def test_rejects_inactive_store():
    store = replace(make_store(), status=StoreStatus.BLOCKED)
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_store_without_email():
    store = replace(make_store(), email=None)
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_when_there_is_no_active_credential():
    store = make_store()
    credential = replace(make_credential(store), revoked_at=NOW)
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[credential],
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_when_there_are_multiple_active_credentials():
    store = make_store()
    credentials = [
        make_credential(store),
        make_credential(store),
    ]
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=credentials,
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_when_another_request_is_pending():
    store = make_store()
    use_case, rotations, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    first = execute(use_case, store)

    assert first is not None
    assert execute(use_case, store) is None
    assert len(rotations.requests) == 1
    assert len(notifier.sent) == 1


def test_rejects_when_cooldown_has_not_elapsed():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
        latest=NOW - timedelta(seconds=30),
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_when_hourly_limit_is_reached():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
        count=5,
    )

    assert execute(use_case, store) is None
    assert notifier.sent == []


def test_rejects_empty_new_key_hash():
    store = make_store()
    use_case, _, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )

    assert execute(use_case, store, key_hash="") is None
    assert notifier.sent == []


def test_expires_old_pending_request_and_creates_new_request():
    store = make_store()
    use_case, rotations, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    old_request = execute(use_case, store)
    assert old_request is not None

    use_case.clock = lambda: old_request.expires_at
    new_operation_id = uuid4()

    new_request = execute(use_case, store, new_operation_id)

    assert new_request is not None
    assert new_request.operation_id == new_operation_id
    assert new_request.status == CredentialRotationStatus.PENDING

    expired = rotations.get_by_operation_id(old_request.operation_id)
    assert expired is not None
    assert expired.status == CredentialRotationStatus.EXPIRED
    assert len(notifier.sent) == 2


def test_repeated_expired_operation_is_marked_expired_and_rejected():
    store = make_store()
    use_case, rotations, notifier = make_use_case(
        store=store,
        credentials=[make_credential(store)],
    )
    operation_id = uuid4()
    request = execute(use_case, store, operation_id)
    assert request is not None

    use_case.clock = lambda: request.expires_at

    assert execute(use_case, store, operation_id) is None

    expired = rotations.get_by_operation_id(operation_id)
    assert expired is not None
    assert expired.status == CredentialRotationStatus.EXPIRED
    assert len(notifier.sent) == 1
