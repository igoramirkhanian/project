from application.store_repository import StoreRepository
from domain.store import Store


class RegisterStoreUseCase:
    def __init__(self, repository: StoreRepository):
        self.repository = repository

    def execute(
        self,
        name: str = "",
        email: str | None = None,
        phone: str | None = None,
    ) -> Store:
        store = Store.create(
            name=name,
            email=email,
            phone=phone,
        )

        self.repository.save(store)

        return store
