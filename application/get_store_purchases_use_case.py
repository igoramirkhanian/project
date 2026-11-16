from uuid import UUID

from application.purchase_repository import StorePurchasesRepository
from domain.purchase import Purchase


class GetStorePurchasesUseCase:

    def __init__(self, repository: StorePurchasesRepository):
        self.repository = repository

    def execute(self, store_id: UUID) -> list[Purchase]:
        return self.repository.get_by_store(store_id)
