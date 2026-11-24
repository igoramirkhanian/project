from dataclasses import replace
from uuid import UUID

import pytest

from application.change_store_status_use_case import (
    ChangeStoreStatusUseCase,
)
from domain.store import Store
from domain.store_status import StoreStatus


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

    def get_by_email(self, email: str) -> Store | None:
        return next(
            (store for store in self.stores if store.email == email),
            None,
        )

    def update(self, store: Store) -> None:
        for index, existing_store in enumerate(self.stores):
            if existing_store.id == store.id:
                self.stores[index] = store
                return


def test_change_store_status():
    repository = FakeStoreRepository()
    store = Store.create(name="Example Store")
    repository.save(store)

    use_case = ChangeStoreStatusUseCase(repository)

    use_case.execute(store.id, StoreStatus.ACTIVE)

    updated_store = repository.get_by_id(store.id)

    assert updated_store is not None
    assert updated_store.status == StoreStatus.ACTIVE
    assert store.status == StoreStatus.PENDING


def test_change_status_for_unknown_store():
    repository = FakeStoreRepository()
    use_case = ChangeStoreStatusUseCase(repository)

    with pytest.raises(ValueError, match="Store not found"):
        use_case.execute(UUID(int=1), StoreStatus.ACTIVE)


def test_change_store_status_to_blocked():
    repository = FakeStoreRepository()
    store = replace(
        Store.create(name="Example Store"),
        status=StoreStatus.ACTIVE,
    )
    repository.save(store)

    use_case = ChangeStoreStatusUseCase(repository)

    use_case.execute(store.id, StoreStatus.BLOCKED)

    updated_store = repository.get_by_id(store.id)

    assert updated_store is not None
    assert updated_store.status == StoreStatus.BLOCKED


@pytest.mark.parametrize(
    ("current_status", "new_status"),
    [
        (StoreStatus.PENDING, StoreStatus.BLOCKED),
        (StoreStatus.ACTIVE, StoreStatus.PENDING),
        (StoreStatus.BLOCKED, StoreStatus.PENDING),
        (StoreStatus.PENDING, StoreStatus.PENDING),
        (StoreStatus.ACTIVE, StoreStatus.ACTIVE),
        (StoreStatus.BLOCKED, StoreStatus.BLOCKED),
    ],
)
def test_rejects_invalid_status_transition(
    current_status: StoreStatus,
    new_status: StoreStatus,
):
    repository = FakeStoreRepository()
    store = replace(
        Store.create(name="Example Store"),
        status=current_status,
    )
    repository.save(store)

    use_case = ChangeStoreStatusUseCase(repository)

    with pytest.raises(
        ValueError,
        match="Invalid store status transition",
    ):
        use_case.execute(store.id, new_status)

    updated_store = repository.get_by_id(store.id)

    assert updated_store is not None
    assert updated_store.status == current_status


def test_change_store_status_persists_in_sqlite(tmp_path):
    from infrastructure.sqlite_store_repository import (
        SQLiteStoreRepository,
    )

    database_path = tmp_path / "stores.db"
    repository = SQLiteStoreRepository(database_path)

    store = Store.create(name="SQLite Store")
    repository.save(store)

    use_case = ChangeStoreStatusUseCase(repository)
    use_case.execute(store.id, StoreStatus.ACTIVE)

    reopened_repository = SQLiteStoreRepository(database_path)
    restored_store = reopened_repository.get_by_id(store.id)

    assert restored_store is not None
    assert restored_store.status == StoreStatus.ACTIVE
