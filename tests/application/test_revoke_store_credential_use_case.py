from datetime import UTC, datetime
from uuid import UUID

import pytest

from application.revoke_store_credential_use_case import (
    RevokeStoreCredentialUseCase,
)
from domain.store_credential import StoreCredential


class FakeCredentialRepository:
    def __init__(self, credential: StoreCredential | None = None):
        self.credential = credential
        self.updated: list[StoreCredential] = []

    def save(self, credential: StoreCredential) -> None:
        self.credential = credential

    def get_by_id(self, credential_id: UUID) -> StoreCredential | None:
        if self.credential is not None and self.credential.id == credential_id:
            return self.credential
        return None

    def get_by_key_hash(self, key_hash: str) -> StoreCredential | None:
        if self.credential is not None and self.credential.key_hash == key_hash:
            return self.credential
        return None

    def get_by_store_id(self, store_id: UUID) -> list[StoreCredential]:
        if self.credential is not None and self.credential.store_id == store_id:
            return [self.credential]
        return []

    def update(self, credential: StoreCredential) -> None:
        self.updated.append(credential)
        self.credential = credential


def test_revoke_own_credential():
    credential = StoreCredential.create(
        store_id=UUID("00000000-0000-0000-0000-000000000001"),
        key_hash="test-hash",
    )
    repository = FakeCredentialRepository(credential)
    use_case = RevokeStoreCredentialUseCase(repository)

    use_case.execute(
        credential.store_id,
        credential.id,
    )

    assert len(repository.updated) == 1
    assert repository.updated[0].id == credential.id
    assert repository.updated[0].store_id == credential.store_id
    assert repository.updated[0].revoked_at is not None
    assert repository.updated[0].revoked_at.tzinfo == UTC


def test_revoke_rejects_unknown_credential():
    repository = FakeCredentialRepository()
    use_case = RevokeStoreCredentialUseCase(repository)

    with pytest.raises(ValueError, match="Credential not found"):
        use_case.execute(
            UUID("00000000-0000-0000-0000-000000000001"),
            UUID("00000000-0000-0000-0000-000000000002"),
        )

    assert repository.updated == []


def test_revoke_rejects_another_stores_credential():
    credential = StoreCredential.create(
        store_id=UUID("00000000-0000-0000-0000-000000000001"),
        key_hash="test-hash",
    )
    repository = FakeCredentialRepository(credential)
    use_case = RevokeStoreCredentialUseCase(repository)

    with pytest.raises(ValueError, match="Credential not found"):
        use_case.execute(
            UUID("00000000-0000-0000-0000-000000000002"),
            credential.id,
        )

    assert repository.updated == []


def test_revoke_rejects_already_revoked_credential():
    credential = StoreCredential.create(
        store_id=UUID("00000000-0000-0000-0000-000000000001"),
        key_hash="test-hash",
    )
    credential = StoreCredential(
        id=credential.id,
        store_id=credential.store_id,
        key_hash=credential.key_hash,
        created_at=credential.created_at,
        revoked_at=datetime.now(UTC),
    )
    repository = FakeCredentialRepository(credential)
    use_case = RevokeStoreCredentialUseCase(repository)

    with pytest.raises(ValueError, match="Credential already revoked"):
        use_case.execute(
            credential.store_id,
            credential.id,
        )

    assert repository.updated == []
