from uuid import UUID

import pytest

from domain.store import Store


def test_store_has_unique_id():
    store = Store.create()

    assert isinstance(store.id, UUID)


def test_each_store_gets_unique_id():
    store_1 = Store.create()
    store_2 = Store.create()

    assert store_1.id != store_2.id


def test_store_is_immutable():
    store = Store.create()

    with pytest.raises(AttributeError):
        store.id = UUID(int=0)  # pyright: ignore[reportAttributeAccessIssue]
