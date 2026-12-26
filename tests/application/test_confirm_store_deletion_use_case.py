from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from application.confirm_store_deletion_use_case import (
    ConfirmStoreDeletionUseCase,
)
from domain.store_deletion_request import StoreDeletionRequest
from domain.store_deletion_status import StoreDeletionStatus

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


class FakeUnitOfWork:
    @property
    def connection(self):
        return None

    @contextmanager
    def transaction(self) -> Iterator[object]:
        yield object()


class FakeDeletionRepository:
    def __init__(self, request):
        self.requests = {request.operation_id: request}
        self.fail_update = False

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
        if self.fail_update:
            raise RuntimeError("Simulated repository failure")
        self.requests[request.operation_id] = request


class FakeChallengeProvider:
    def digest(self, value):
        return f"hash:{value}"

    def generate(self):
        return "123456"


class FakeDeleteStoreUseCase:
    def __init__(self, error=None):
        self.error = error
        self.received_store_ids = []

    def execute(self, store_id):
        self.received_store_ids.append(store_id)

        if self.error is not None:
            raise self.error

        return True


def make_request():
    return StoreDeletionRequest.create(
        operation_id=uuid4(),
        store_id=uuid4(),
        email="owner@example.com",
        challenge_hash="hash:123456",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=30),
    )


def make_use_case(request=None, delete_error=None, now=NOW):
    request = request or make_request()
    repository = FakeDeletionRepository(request)
    delete_use_case = FakeDeleteStoreUseCase(error=delete_error)

    use_case = ConfirmStoreDeletionUseCase(
        deletion_request_repository=repository,
        delete_store_use_case=delete_use_case,
        unit_of_work=FakeUnitOfWork(),
        challenge_provider=FakeChallengeProvider(),
        clock=lambda: now,
    )

    return use_case, repository, delete_use_case, request


def test_successfully_confirms_and_deletes_store():
    use_case, repository, delete_use_case, request = make_use_case()

    result = use_case.execute(request.operation_id, "123456")

    assert result is True
    assert delete_use_case.received_store_ids == [request.store_id]

    completed = repository.get_by_operation_id(request.operation_id)
    assert completed is not None
    assert completed.status == StoreDeletionStatus.COMPLETED
    assert completed.confirmed_at == NOW


def test_wrong_code_increments_failed_attempts():
    use_case, repository, delete_use_case, request = make_use_case()

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "000000")

    updated = repository.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 1
    assert updated.status == StoreDeletionStatus.PENDING
    assert delete_use_case.received_store_ids == []


def test_fifth_wrong_attempt_locks_request():
    use_case, repository, delete_use_case, request = make_use_case()

    for _ in range(5):
        with pytest.raises(ValueError):
            use_case.execute(request.operation_id, "000000")

    updated = repository.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.failed_attempts == 5
    assert updated.status == StoreDeletionStatus.LOCKED
    assert delete_use_case.received_store_ids == []


def test_expired_request_is_marked_expired():
    request = make_request()
    use_case, repository, delete_use_case, _ = make_use_case(
        request=request,
        now=request.expires_at,
    )

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "123456")

    updated = repository.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.status == StoreDeletionStatus.EXPIRED
    assert delete_use_case.received_store_ids == []


def test_repeated_confirmation_does_not_delete_store_twice():
    use_case, repository, delete_use_case, request = make_use_case()

    assert use_case.execute(request.operation_id, "123456") is True
    assert use_case.execute(request.operation_id, "123456") is True

    assert delete_use_case.received_store_ids == [request.store_id]

    completed = repository.get_by_operation_id(request.operation_id)
    assert completed is not None
    assert completed.status == StoreDeletionStatus.COMPLETED


def test_vault_failure_keeps_request_confirmed_for_retry():
    use_case, repository, delete_store, request = make_use_case(
        delete_error=RuntimeError("Vault unavailable"),
    )

    with pytest.raises(RuntimeError, match="Vault unavailable"):
        use_case.execute(request.operation_id, "123456")

    confirmed = repository.get_by_operation_id(request.operation_id)
    assert confirmed is not None
    assert confirmed.status == StoreDeletionStatus.CONFIRMED

    delete_store.error = None

    assert use_case.execute(request.operation_id, "123456") is True
    assert delete_store.received_store_ids == [
        request.store_id,
        request.store_id,
    ]

    completed = repository.get_by_operation_id(request.operation_id)
    assert completed is not None
    assert completed.status == StoreDeletionStatus.COMPLETED


def test_blank_code_is_rejected():
    use_case, _, delete_store, request = make_use_case()

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "  ")

    assert delete_store.received_store_ids == []


def test_missing_request_does_not_call_deletion():
    use_case, _, delete_store, _ = make_use_case()

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(uuid4(), "123456")

    assert delete_store.received_store_ids == []


def test_repository_failure_does_not_call_deletion():
    use_case, repository, delete_store, request = make_use_case()
    repository.fail_update = True

    with pytest.raises(RuntimeError, match="Simulated repository failure"):
        use_case.execute(request.operation_id, "123456")

    assert delete_store.received_store_ids == []


def test_locked_request_rejects_correct_code():
    request = make_request()
    for _ in range(5):
        request = request.record_failed_attempt(5)

    use_case, repository, delete_store, _ = make_use_case(request=request)

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "123456")

    assert delete_store.received_store_ids == []

    updated = repository.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.status == StoreDeletionStatus.LOCKED


def test_wrong_code_does_not_update_locked_request():
    request = make_request()
    for _ in range(5):
        request = request.record_failed_attempt(5)

    use_case, repository, delete_store, _ = make_use_case(request=request)

    with pytest.raises(ValueError, match="Invalid or expired"):
        use_case.execute(request.operation_id, "000000")

    updated = repository.get_by_operation_id(request.operation_id)
    assert updated is not None
    assert updated.status == StoreDeletionStatus.LOCKED
    assert updated.failed_attempts == 5
    assert delete_store.received_store_ids == []


def test_unexpected_value_error_from_deletion_is_propagated():
    use_case, repository, delete_store, request = make_use_case(
        delete_error=ValueError("Vault integrity error"),
    )

    with pytest.raises(ValueError, match="Vault integrity error"):
        use_case.execute(request.operation_id, "123456")

    confirmed = repository.get_by_operation_id(request.operation_id)
    assert confirmed is not None
    assert confirmed.status == StoreDeletionStatus.CONFIRMED
    assert delete_store.received_store_ids == [request.store_id]


def test_store_not_found_error_still_completes_deletion_request():
    use_case, repository, delete_store, request = make_use_case(
        delete_error=ValueError("Store not found"),
    )

    assert use_case.execute(request.operation_id, "123456") is True

    completed = repository.get_by_operation_id(request.operation_id)
    assert completed is not None
    assert completed.status == StoreDeletionStatus.COMPLETED
    assert delete_store.received_store_ids == [request.store_id]


def test_missing_request_after_store_deletion_raises_runtime_error(monkeypatch):
    use_case, repository, delete_store, request = make_use_case()

    original_get = repository.get_by_operation_id
    calls = 0

    def get_request(operation_id):
        nonlocal calls
        calls += 1

        if calls == 2:
            return None

        return original_get(operation_id)

    monkeypatch.setattr(repository, "get_by_operation_id", get_request)

    with pytest.raises(
        RuntimeError,
        match="Store deletion request was not found",
    ):
        use_case.execute(request.operation_id, "123456")

    assert calls == 2
    assert delete_store.received_store_ids == [request.store_id]


def test_confirmed_request_without_store_id_is_rejected():
    from dataclasses import replace

    use_case, repository, delete_store, request = make_use_case()

    confirmed_request = replace(
        request,
        status=StoreDeletionStatus.CONFIRMED,
        store_id=None,
    )
    repository.update(confirmed_request)

    with pytest.raises(ValueError, match="Invalid or expired confirmation code"):
        use_case.execute(request.operation_id, "123456")

    assert delete_store.received_store_ids == []


def test_unexpected_request_status_after_deletion_raises_runtime_error(
    monkeypatch,
):
    from dataclasses import replace

    use_case, repository, delete_store, request = make_use_case()

    original_execute = delete_store.execute

    def execute_and_lock(store_id):
        result = original_execute(store_id)
        current = repository.get_by_operation_id(request.operation_id)
        assert current is not None
        repository.update(replace(current, status=StoreDeletionStatus.LOCKED))
        return result

    monkeypatch.setattr(delete_store, "execute", execute_and_lock)

    with pytest.raises(
        RuntimeError,
        match="Store deletion request has an unexpected status",
    ):
        use_case.execute(request.operation_id, "123456")

    assert delete_store.received_store_ids == [request.store_id]


def test_completed_request_after_deletion_is_accepted(monkeypatch):
    from dataclasses import replace

    use_case, repository, delete_store, request = make_use_case()

    original_execute = delete_store.execute

    def execute_and_complete(store_id):
        result = original_execute(store_id)
        current = repository.get_by_operation_id(request.operation_id)
        assert current is not None
        repository.update(replace(current, status=StoreDeletionStatus.COMPLETED))
        return result

    monkeypatch.setattr(delete_store, "execute", execute_and_complete)

    assert use_case.execute(request.operation_id, "123456") is True

    completed = repository.get_by_operation_id(request.operation_id)
    assert completed is not None
    assert completed.status == StoreDeletionStatus.COMPLETED
    assert delete_store.received_store_ids == [request.store_id]
