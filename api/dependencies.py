import os
from decimal import Decimal
from pathlib import Path

from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from application.add_purchases_use_case import AddPurchasesUseCase
from application.apply_accruals_use_case import ApplyAccrualsUseCase
from application.recast_service import RecastService
from application.run_accrual_cycle_use_case import (
    RunAccrualCycleUseCase,
)
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)
from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)


def get_purchase_database_path() -> Path:
    configured_path = os.getenv("PURCHASES_DATABASE_PATH")

    if configured_path:
        return Path(configured_path)

    return Path(__file__).resolve().parent.parent / "purchases.db"


def get_add_purchases_use_case() -> AddPurchasesUseCase:
    repository = SQLitePurchaseRepository(get_purchase_database_path())

    return AddPurchasesUseCase(repository)


def get_add_purchases_and_run_accrual_cycle_use_case():
    repository = SQLitePurchaseRepository(get_purchase_database_path())

    add_purchases = AddPurchasesUseCase(repository)

    recast_service = RecastService(
        calculator=NumpyDaskDistributionCalculator(),
        scale_factor=Decimal("0.1"),
        max_percentage=Decimal("0.25"),
    )

    apply_accruals = ApplyAccrualsUseCase(repository)

    run_accrual_cycle = RunAccrualCycleUseCase(
        repository=repository,
        recast_service=recast_service,
        apply_accruals=apply_accruals,
    )

    return AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=add_purchases,
        run_accrual_cycle=run_accrual_cycle,
    )
