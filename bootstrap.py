from application.apply_accruals_use_case import ApplyAccrualsUseCase
from application.calculate_purchases_use_case import (
    CalculatePurchasesUseCase,
)
from application.purchase_repository import AccrualsRepository
from application.recast_service import RecastService
from application.register_store_use_case import RegisterStoreUseCase
from application.store_repository import StoreRepository
from config import MAX_PERCENTAGE, SCALE_FACTOR
from infrastructure.decimal_distribution import (
    DecimalDistributionCalculator,
)


def create_recast_service() -> RecastService:
    return RecastService(
        calculator=DecimalDistributionCalculator(),
        scale_factor=SCALE_FACTOR,
        max_percentage=MAX_PERCENTAGE,
    )


def create_calculate_purchases_use_case() -> CalculatePurchasesUseCase:
    return CalculatePurchasesUseCase(
        recast_service=create_recast_service(),
    )


def create_apply_accruals_use_case(
    repository: AccrualsRepository,
) -> ApplyAccrualsUseCase:
    return ApplyAccrualsUseCase(
        repository=repository,
        max_percentage=MAX_PERCENTAGE,
    )


def create_register_store_use_case(
    repository: StoreRepository,
) -> RegisterStoreUseCase:
    return RegisterStoreUseCase(repository=repository)


from application.change_store_status_use_case import (
    ChangeStoreStatusUseCase,
)


def create_change_store_status_use_case(
    repository: StoreRepository,
) -> ChangeStoreStatusUseCase:
    return ChangeStoreStatusUseCase(repository=repository)
