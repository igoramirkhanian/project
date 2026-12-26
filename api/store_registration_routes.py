from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from api.store_registration_dependencies import (
    get_create_store_registration_request_use_case,
    get_resend_store_registration_confirmation_use_case,
    get_store_registration_status_use_case,
)
from application.create_store_registration_request_use_case import (
    CreateStoreRegistrationRequestUseCase,
)
from application.dto.store_registration_dto import (
    CreateStoreRegistrationRequest,
    ResendStoreRegistrationConfirmationRequest,
)
from application.get_store_registration_status_use_case import (
    GetStoreRegistrationStatusUseCase,
)
from application.resend_store_registration_confirmation_use_case import (
    ResendStoreRegistrationConfirmationUseCase,
)

router = APIRouter()


@router.post(
    "/stores/registration",
    status_code=status.HTTP_202_ACCEPTED,
)
def create_store_registration(
    data: CreateStoreRegistrationRequest,
    use_case: CreateStoreRegistrationRequestUseCase = Depends(  # noqa: B008
        get_create_store_registration_request_use_case
    ),
):
    result = use_case.execute(
        name=data.name,
        email=data.email,
        phone=data.phone,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already in use",
        )

    return {
        "message": (
            "Если регистрация возможна, код подтверждения "
            "будет отправлен на указанный адрес."
        ),
        "request_id": str(result.request.id),
    }


@router.post(
    "/stores/registration/resend",
    status_code=status.HTTP_202_ACCEPTED,
)
def resend_store_registration_confirmation(
    data: ResendStoreRegistrationConfirmationRequest,
    use_case: ResendStoreRegistrationConfirmationUseCase = Depends(  # noqa: B008
        get_resend_store_registration_confirmation_use_case
    ),
):
    use_case.execute(data.email)

    return {
        "message": (
            "Если регистрация возможна, код подтверждения "
            "будет отправлен на указанный адрес."
        )
    }


@router.get("/stores/registration/{request_id}/status")
def get_store_registration_status(
    request_id: UUID,
    use_case: GetStoreRegistrationStatusUseCase = Depends(  # noqa: B008
        get_store_registration_status_use_case
    ),
):
    result = use_case.execute(request_id)
    return {"status": result.status}
