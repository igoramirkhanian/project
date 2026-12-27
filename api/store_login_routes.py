from fastapi import APIRouter, Depends, HTTPException, status

from api.dependencies import get_login_store_use_case
from application.dto.store_login_dto import (
    StoreLoginRequest,
    StoreLoginResponse,
)
from application.login_store_use_case import LoginStoreUseCase

router = APIRouter()


@router.post(
    "/stores/login",
    response_model=StoreLoginResponse,
)
def login_store(
    data: StoreLoginRequest,
    use_case: LoginStoreUseCase = Depends(get_login_store_use_case),  # noqa: B008
):
    try:
        store_id, credential_id = use_case.execute_with_credential(
            email=data.email,
            api_key=data.api_key,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or API key",
        ) from error

    return StoreLoginResponse(
        store_id=store_id,
        credential_id=credential_id,
        message="Вход выполнен!",
    )
