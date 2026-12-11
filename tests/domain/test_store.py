from datetime import UTC, datetime
from uuid import UUID

import pytest

from domain.store import Store
from domain.store_status import StoreStatus


def test_store_has_unique_id():
    store = Store.create()

    assert isinstance(store.id, UUID)


def test_each_store_gets_unique_id():
    store_1 = Store.create()
    store_2 = Store.create()

    assert store_1.id != store_2.id


def test_store_is_immutable():
    store = Store.create()
    attribute = "id"
    value = UUID(int=0)

    with pytest.raises(AttributeError):
        setattr(store, attribute, value)


def test_store_has_name_and_contacts():
    store = Store.create(
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
    )

    assert store.name == "Example Store"
    assert store.email == "store@example.com"
    assert store.phone == "+123456789"


def test_store_contacts_can_be_empty():
    store = Store.create()

    assert store.email is None
    assert store.phone is None


def test_new_store_has_pending_status():
    store = Store.create()

    assert store.status == StoreStatus.PENDING


def test_store_has_utc_creation_time():
    store = Store.create()

    assert isinstance(store.created_at, datetime)
    assert store.created_at.tzinfo == UTC


def test_store_creation_time_is_generated():
    store_1 = Store.create()
    store_2 = Store.create()

    assert store_1.created_at <= store_2.created_at


def test_store_name_is_immutable():
    store = Store.create(name="Example Store")
    attribute = "name"
    value = "Another Store"

    with pytest.raises(AttributeError):
        setattr(store, attribute, value)


def test_store_status_is_immutable():
    store = Store.create()
    attribute = "status"
    value = StoreStatus.ACTIVE

    with pytest.raises(AttributeError):
        setattr(store, attribute, value)


def test_store_name_is_empty_by_default():
    store = Store.create()

    assert store.name == ""
