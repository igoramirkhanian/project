import os
import secrets
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv
from fastapi import Depends, Header, HTTPException, Request

from api.repository_provider import (
    RepositoryProvider,
)
from api.repository_provider import (
    get_repository_provider as get_or_create_repository_provider,
)
from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from application.add_purchases_use_case import AddPurchasesUseCase
from application.authenticate_store_use_case import AuthenticateStoreUseCase
from application.calculate_purchases_use_case import CalculatePurchasesUseCase
from application.change_store_status_use_case import ChangeStoreStatusUseCase
from application.create_store_credential_use_case import CreateStoreCredentialUseCase
from application.get_store_purchases_use_case import GetStorePurchasesUseCase
from application.initialize_bonus_ledger_use_case import (
    InitializeBonusLedgerUseCase,
)
from application.login_store_use_case import LoginStoreUseCase
from application.record_bonus_calculation_use_case import (
    RecordBonusCalculationUseCase,
)
from application.register_store_use_case import RegisterStoreUseCase
from application.revoke_store_credential_use_case import RevokeStoreCredentialUseCase
from application.run_accrual_cycle_use_case import RunAccrualCycleUseCase
from bootstrap import (
    create_apply_accruals_use_case,
    create_calculate_purchases_use_case,
    create_change_store_status_use_case,
    create_recast_service,
    create_register_store_use_case,
)
from infrastructure.sqlite_bonus_calculation_repository import (
    SQLiteBonusCalculationRepository,
)
from infrastructure.sqlite_bonus_ledger_repository import (
    SQLiteBonusLedgerRepository,
)
from infrastructure.sqlite_client_bonus_balance_repository import (
    SQLiteClientBonusBalanceRepository,
)
from infrastructure.sqlite_purchase_repository import SQLitePurchaseRepository
from infrastructure.sqlite_unit_of_work import SQLiteUnitOfWork

load_dotenv()


def get_purchase_database_path() -> Path:
    configured_path = os.getenv("PURCHASES_DATABASE_PATH")

    if configured_path:
        return Path(configured_path)

    return Path(__file__).resolve().parent.parent / "purchases.db"


def get_request_repository_provider(
    request: Request,
) -> RepositoryProvider:
    return get_or_create_repository_provider(
        request,
        get_purchase_database_path(),
    )


def get_calculate_purchases_use_case() -> CalculatePurchasesUseCase:
    return create_calculate_purchases_use_case()


def get_add_purchases_and_run_accrual_cycle_use_case():
    database_path = get_purchase_database_path()

    unit_of_work = SQLiteUnitOfWork(database_path)

    repository = SQLitePurchaseRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    add_purchases = AddPurchasesUseCase(repository)

    ledger_repository = SQLiteBonusLedgerRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    projection_repository = SQLiteClientBonusBalanceRepository(
        database_path,
        unit_of_work=unit_of_work,
    )
    initialize_bonus_ledger = InitializeBonusLedgerUseCase(
        ledger_repository=ledger_repository,
        purchase_balances_repository=repository,
        client_bonus_balance_repository=projection_repository,
    )

    calculation_repository = SQLiteBonusCalculationRepository(
        database_path,
        unit_of_work=unit_of_work,
    )

    record_bonus_calculation = RecordBonusCalculationUseCase(
        ledger_repository=ledger_repository,
        client_bonus_balance_repository=projection_repository,
    )

    recast_service = create_recast_service()

    apply_accruals = create_apply_accruals_use_case(repository)

    run_accrual_cycle = RunAccrualCycleUseCase(
        repository=repository,
        recast_service=recast_service,
        apply_accruals=apply_accruals,
    )

    return AddPurchasesAndRunAccrualCycleUseCase(
        add_purchases=add_purchases,
        run_accrual_cycle=run_accrual_cycle,
        unit_of_work=unit_of_work,
        initialize_bonus_ledger=initialize_bonus_ledger,
        purchase_balances_repository=repository,
        record_bonus_calculation=record_bonus_calculation,
        bonus_calculation_repository=calculation_repository,
    )


def get_register_store_use_case(
    request: Request,
) -> RegisterStoreUseCase:
    provider = get_request_repository_provider(request)

    return create_register_store_use_case(provider.store_repository)


def get_change_store_status_use_case(
    request: Request,
) -> ChangeStoreStatusUseCase:
    provider = get_request_repository_provider(request)

    return create_change_store_status_use_case(provider.store_repository)


def get_create_store_credential_use_case(
    request: Request,
) -> CreateStoreCredentialUseCase:
    provider = get_request_repository_provider(request)

    return CreateStoreCredentialUseCase(
        store_repository=provider.store_repository,
        credential_repository=provider.store_credential_repository,
    )


def get_revoke_store_credential_use_case(
    request: Request,
) -> RevokeStoreCredentialUseCase:
    provider = get_request_repository_provider(request)

    return RevokeStoreCredentialUseCase(
        credential_repository=provider.store_credential_repository,
    )


def get_authenticate_store_use_case(
    request: Request,
) -> AuthenticateStoreUseCase:
    provider = get_request_repository_provider(request)

    return AuthenticateStoreUseCase(
        store_repository=provider.store_repository,
        credential_repository=provider.store_credential_repository,
    )


def get_login_store_use_case(
    request: Request,
) -> LoginStoreUseCase:
    provider = get_request_repository_provider(request)

    authenticate_use_case = AuthenticateStoreUseCase(
        store_repository=provider.store_repository,
        credential_repository=provider.store_credential_repository,
    )

    return LoginStoreUseCase(
        store_repository=provider.store_repository,
        authenticate_store_use_case=authenticate_use_case,
    )


def get_admin_api_key(
    admin_api_key: str | None = Header(
        default=None,
        alias="X-Admin-API-Key",
    ),
) -> None:
    configured_key = os.getenv("ADMIN_API_KEY")

    if (
        not configured_key
        or not admin_api_key
        or not secrets.compare_digest(admin_api_key, configured_key)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing admin API key",
        )


def get_authenticated_store_id(
    api_key: str = Header(..., alias="X-API-Key"),
    use_case: AuthenticateStoreUseCase = Depends(  # noqa: B008
        get_authenticate_store_use_case
    ),
) -> UUID:
    try:
        return use_case.execute(api_key)
    except ValueError as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive API key",
        ) from error


def get_store_purchases_use_case(
    request: Request,
) -> GetStorePurchasesUseCase:
    provider = get_request_repository_provider(request)

    return GetStorePurchasesUseCase(provider.purchase_repository)
