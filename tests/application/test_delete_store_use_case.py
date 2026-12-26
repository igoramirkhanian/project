from uuid import UUID, uuid4

import pytest

from application.delete_store_use_case import DeleteStoreUseCase


class FakeStoreDeletionRepository:
    def __init__(self, result: bool = False, error: Exception | None = None):
        self.result = result
        self.error = error
        self.received_store_id: UUID | None = None
        self.called = False

    def delete_store(self, store_id: UUID) -> bool:
        self.called = True
        self.received_store_id = store_id

        if self.error is not None:
            raise self.error

        return self.result


class FakeCredentialVault:
    def __init__(self, result: bool = False, error: Exception | None = None):
        self.result = result
        self.error = error
        self.received_store_id: str | None = None
        self.called = False

    def delete(self, store_id: str) -> bool:
        self.called = True
        self.received_store_id = store_id

        if self.error is not None:
            raise self.error

        return self.result


def test_delete_store_deletes_database_data_and_credential():
    store_id = uuid4()
    repository = FakeStoreDeletionRepository(result=True)
    vault = FakeCredentialVault(result=True)

    result = DeleteStoreUseCase(repository, vault).execute(store_id)

    assert result is True
    assert repository.received_store_id == store_id
    assert vault.received_store_id == str(store_id)


def test_delete_store_succeeds_when_credential_was_already_absent():
    repository = FakeStoreDeletionRepository(result=True)
    vault = FakeCredentialVault(result=False)

    result = DeleteStoreUseCase(repository, vault).execute(uuid4())

    assert result is True


def test_delete_store_retry_succeeds_when_only_credential_remains():
    repository = FakeStoreDeletionRepository(result=False)
    vault = FakeCredentialVault(result=True)

    result = DeleteStoreUseCase(repository, vault).execute(uuid4())

    assert result is True


def test_delete_store_raises_when_nothing_was_found():
    repository = FakeStoreDeletionRepository(result=False)
    vault = FakeCredentialVault(result=False)

    with pytest.raises(ValueError, match="Store not found"):
        DeleteStoreUseCase(repository, vault).execute(uuid4())


def test_credential_vault_is_not_called_when_database_deletion_fails():
    repository = FakeStoreDeletionRepository(error=RuntimeError("Database failure"))
    vault = FakeCredentialVault()

    with pytest.raises(RuntimeError, match="Database failure"):
        DeleteStoreUseCase(repository, vault).execute(uuid4())

    assert vault.called is False


def test_credential_vault_failure_reports_incomplete_deletion():
    repository = FakeStoreDeletionRepository(result=True)
    vault = FakeCredentialVault(error=OSError("Vault unavailable"))

    with pytest.raises(RuntimeError, match="Retry using the same store ID") as exc:
        DeleteStoreUseCase(repository, vault).execute(uuid4())

    assert isinstance(exc.value.__cause__, OSError)


def test_store_id_is_passed_to_both_dependencies():
    store_id = uuid4()
    repository = FakeStoreDeletionRepository(result=True)
    vault = FakeCredentialVault(result=True)

    DeleteStoreUseCase(repository, vault).execute(store_id)

    assert repository.called is True
    assert vault.called is True
    assert repository.received_store_id == store_id
    assert vault.received_store_id == str(store_id)
