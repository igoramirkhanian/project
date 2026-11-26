from uuid import UUID

from application.apply_accruals_use_case import ApplyAccrualsUseCase
from application.calculate_purchases_use_case import (
    CalculatePurchasesUseCase,
)
from application.purchase_repository import AccrualsRepository
from application.recast_service import RecastService
from application.register_store_use_case import RegisterStoreUseCase
from application.store_repository import StoreRepository
from bootstrap import (
    create_apply_accruals_use_case,
    create_calculate_purchases_use_case,
    create_recast_service,
    create_register_store_use_case,
)
from config import MAX_PERCENTAGE, SCALE_FACTOR
from domain.purchase import Purchase
from domain.store import Store
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


class FakeAccrualsRepository:
    def get_by_ids(self, ids: list[UUID]) -> list[Purchase]:
        return []

    def update_accruals(self, purchases: list[Purchase]) -> None:
        pass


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
        pass


def test_create_recast_service_uses_central_configuration():
    service = create_recast_service()

    assert isinstance(service, RecastService)
    assert isinstance(service.calculator, NumpyDaskDistributionCalculator)
    assert service.scale_factor == SCALE_FACTOR
    assert service.limiter.max_percentage == MAX_PERCENTAGE


def test_create_calculate_purchases_use_case():
    use_case = create_calculate_purchases_use_case()

    assert isinstance(use_case, CalculatePurchasesUseCase)
    assert isinstance(use_case.recast_service, RecastService)


def test_create_apply_accruals_use_case_uses_central_configuration():
    repository: AccrualsRepository = FakeAccrualsRepository()

    use_case = create_apply_accruals_use_case(repository)

    assert isinstance(use_case, ApplyAccrualsUseCase)
    assert use_case.repository is repository
    assert use_case.max_percentage == MAX_PERCENTAGE


def test_create_register_store_use_case():
    repository: StoreRepository = FakeStoreRepository()

    use_case = create_register_store_use_case(repository)

    assert isinstance(use_case, RegisterStoreUseCase)
    assert use_case.repository is repository
