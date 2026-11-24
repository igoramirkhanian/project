from datetime import UTC, datetime
from uuid import UUID

import pytest

from domain.store import Store
from domain.store_credential import StoreCredential


def test_credential_has_unique_id():
    credential = StoreCredential.create(
        store_id=Store.create().id,
        key_hash="test_hash",
    )

    assert isinstance(credential.id, UUID)


def test_each_credential_gets_unique_id():
    store_id = Store.create().id

    credential_1 = StoreCredential.create(store_id, "hash_1")
    credential_2 = StoreCredential.create(store_id, "hash_2")

    assert credential_1.id != credential_2.id


def test_credential_belongs_to_store():
    store = Store.create()

    credential = StoreCredential.create(
        store_id=store.id,
        key_hash="test_hash",
    )

    assert credential.store_id == store.id


def test_credential_stores_key_hash():
    credential = StoreCredential.create(
        store_id=Store.create().id,
        key_hash="test_hash",
    )

    assert credential.key_hash == "test_hash"


def test_credential_has_utc_creation_time():
    credential = StoreCredential.create(
        store_id=Store.create().id,
        key_hash="test_hash",
    )

    assert isinstance(credential.created_at, datetime)
    assert credential.created_at.tzinfo == UTC


def test_new_credential_is_not_revoked():
    credential = StoreCredential.create(
        store_id=Store.create().id,
        key_hash="test_hash",
    )

    assert credential.revoked_at is None
    assert credential.is_active


def test_revoked_credential_is_inactive():
    credential = StoreCredential(
        id=UUID(int=1),
        store_id=Store.create().id,
        key_hash="test_hash",
        revoked_at=datetime.now(UTC),
    )

    assert not credential.is_active


def test_credential_is_immutable():
    credential = StoreCredential.create(
        store_id=Store.create().id,
        key_hash="test_hash",
    )
    attribute = "key_hash"

    with pytest.raises(AttributeError):
        setattr(credential, attribute, "another_hash")
