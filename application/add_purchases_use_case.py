from application.purchase_repository import AddPurchasesRepository
from domain.purchase import Purchase


class AddPurchasesUseCase:

    def __init__(self, repository: AddPurchasesRepository):
        self.repository = repository

    def execute(self, purchases: list[Purchase]) -> int:
        return self.repository.add_new(purchases)
