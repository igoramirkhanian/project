from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Response

from api.dependencies import (
    get_add_purchases_and_run_accrual_cycle_use_case,
    get_admin_api_key,
    get_authenticated_store_id,
    get_calculate_purchases_use_case,
    get_change_store_status_use_case,
    get_create_store_credential_use_case,
    get_register_store_use_case,
    get_revoke_store_credential_use_case,
    get_store_purchases_use_case,
)
from api.store_registration_dependencies import (
    get_confirm_store_registration_use_case,
)
from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from application.calculate_purchases_use_case import (
    CalculatePurchasesUseCase,
)
from application.change_store_status_use_case import ChangeStoreStatusUseCase
from application.confirm_store_registration_use_case import (
    ConfirmStoreRegistrationUseCase,
)
from application.create_store_credential_use_case import (
    CreateStoreCredentialUseCase,
)
from application.dto.purchase_dto import (
    RecastRequest,
    RecastResponse,
    StorePurchasesResponse,
)
from application.dto.purchase_mapper import (
    to_domain,
    to_response,
    to_store_purchase_response,
)
from application.dto.store_credential_dto import StoreCredentialResponse
from application.dto.store_dto import (
    ChangeStoreStatusRequest,
    StoreRequest,
    StoreResponse,
)
from application.dto.store_mapper import to_store_response
from application.dto.store_registration_dto import (
    ConfirmStoreRegistrationRequest,
)
from application.get_store_purchases_use_case import GetStorePurchasesUseCase
from application.idempotency_conflict_error import IdempotencyConflictError
from application.register_store_use_case import RegisterStoreUseCase
from application.revoke_store_credential_use_case import RevokeStoreCredentialUseCase

app = FastAPI()


@app.post("/stores", response_model=StoreResponse, status_code=201)
def register_store(
    data: StoreRequest,
    _: None = Depends(get_admin_api_key),
    use_case: RegisterStoreUseCase = Depends(get_register_store_use_case),  # noqa: B008
):
    store = use_case.execute(
        name=data.name,
        email=data.email,
        phone=data.phone,
    )

    return to_store_response(store)


@app.post(
    "/stores/registration/confirm",
    response_model=StoreCredentialResponse,
)
def confirm_store_registration(
    data: ConfirmStoreRegistrationRequest,
    use_case: ConfirmStoreRegistrationUseCase = Depends(  # noqa: B008
        get_confirm_store_registration_use_case
    ),
):
    try:
        result = use_case.execute(data.email, data.code)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    return StoreCredentialResponse(
        credential_id=result.credential.credential_id,
        store_id=result.credential.store_id,
        secret_key=result.credential.secret_key,
        created_at=result.credential.created_at,
    )


@app.patch("/stores/{store_id}/status", response_model=StoreResponse)
def change_store_status(
    store_id: UUID,
    data: ChangeStoreStatusRequest,
    _: None = Depends(get_admin_api_key),
    use_case: ChangeStoreStatusUseCase = Depends(  # noqa: B008
        get_change_store_status_use_case
    ),
):
    try:
        store = use_case.execute(
            store_id=store_id,
            status=data.status,
        )
    except ValueError as error:
        status_code = 404 if str(error) == "Store not found" else 400

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return to_store_response(store)


@app.post(
    "/stores/{store_id}/credentials",
    response_model=StoreCredentialResponse,
    status_code=201,
)
def create_store_credential(
    store_id: UUID,
    _: None = Depends(get_admin_api_key),
    use_case: CreateStoreCredentialUseCase = Depends(  # noqa: B008
        get_create_store_credential_use_case
    ),
):
    try:
        result = use_case.execute(store_id)
    except ValueError as error:
        status_code = 404 if str(error) == "Store not found" else 400

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return StoreCredentialResponse(
        credential_id=result.credential_id,
        store_id=result.store_id,
        secret_key=result.secret_key,
        created_at=result.created_at,
    )


@app.delete(
    "/stores/{store_id}/credentials/{credential_id}",
    status_code=204,
)
def revoke_store_credential(
    store_id: UUID,
    credential_id: UUID,
    _: None = Depends(get_admin_api_key),
    use_case: RevokeStoreCredentialUseCase = Depends(  # noqa: B008
        get_revoke_store_credential_use_case
    ),
):
    try:
        use_case.execute(
            store_id=store_id,
            credential_id=credential_id,
        )
    except ValueError as error:
        status_code = 404 if str(error) == "Credential not found" else 400

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return Response(status_code=204)


@app.post("/recast", response_model=RecastResponse)
def recast_values(
    data: RecastRequest,
    store_id=Depends(get_authenticated_store_id),  # noqa: B008
    use_case: CalculatePurchasesUseCase = Depends(  # noqa: B008
        get_calculate_purchases_use_case
    ),
):
    purchases = [to_domain(item, store_id) for item in data.items]

    result = use_case.execute(purchases)

    return RecastResponse(items=[to_response(item) for item in result])


@app.post("/purchases", status_code=204)
def add_purchases(
    data: RecastRequest,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
    ),
    store_id=Depends(get_authenticated_store_id),  # noqa: B008
    use_case: AddPurchasesAndRunAccrualCycleUseCase = Depends(  # noqa: B008
        get_add_purchases_and_run_accrual_cycle_use_case
    ),
):
    purchases = [to_domain(item, store_id) for item in data.items]

    try:
        use_case.execute(
            store_id=store_id,
            purchases=purchases,
            idempotency_key=idempotency_key,
        )
    except IdempotencyConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return Response(status_code=204)


@app.get("/purchases", response_model=StorePurchasesResponse)
def get_store_purchases(
    store_id=Depends(get_authenticated_store_id),  # noqa: B008
    use_case: GetStorePurchasesUseCase = Depends(  # noqa: B008
        get_store_purchases_use_case
    ),
):
    purchases = use_case.execute(store_id)

    return StorePurchasesResponse(
        items=[to_store_purchase_response(purchase) for purchase in purchases]
    )


from api.store_registration_routes import router as store_registration_router

app.include_router(store_registration_router)

from api.credential_rotation_routes import router as credential_rotation_router

app.include_router(credential_rotation_router)

from api.credential_recovery_routes import router as credential_recovery_router

app.include_router(credential_recovery_router)

from api.store_login_routes import router as store_login_router

app.include_router(store_login_router)
