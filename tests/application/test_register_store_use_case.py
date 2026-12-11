from uuid import UUID

from application.register_store_use_case import RegisterStoreUseCase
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


def test_register_store_creates_and_saves_store():
    repository = FakeStoreRepository()
    use_case = RegisterStoreUseCase(repository)

    store = use_case.execute(
        name="Example Store",
        email="store@example.com",
        phone="+123456789",
    )

    assert isinstance(store.id, UUID)
    assert store.name == "Example Store"
    assert store.email == "store@example.com"
    assert store.phone == "+123456789"
    assert store.status == StoreStatus.PENDING
    assert repository.stores == [store]


def test_register_store_without_optional_contacts():
    repository = FakeStoreRepository()
    use_case = RegisterStoreUseCase(repository)

    store = use_case.execute(name="Example Store")

    assert store.name == "Example Store"
    assert store.email is None
    assert store.phone is None
    assert repository.stores == [store]


def test_register_store_uses_empty_name_by_default():
    repository = FakeStoreRepository()
    use_case = RegisterStoreUseCase(repository)

    store = use_case.execute()

    assert store.name == ""
    assert repository.stores == [store]
