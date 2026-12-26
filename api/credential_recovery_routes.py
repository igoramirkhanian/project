from fastapi import APIRouter, Depends, HTTPException, status

from api.credential_recovery_dependencies import (
    get_confirm_credential_recovery_use_case,
    get_create_credential_recovery_request_use_case,
    get_credential_recovery_status_use_case,
)
from application.confirm_credential_recovery_use_case import (
    ConfirmCredentialRecoveryUseCase,
)
from application.create_credential_recovery_request_use_case import (
    CreateCredentialRecoveryRequestUseCase,
)
from application.dto.credential_recovery_dto import (
    ConfirmCredentialRecoveryRequest,
    CreateCredentialRecoveryRequest,
    CredentialRecoveryRequestResponse,
    CredentialRecoveryResponse,
    CredentialRecoveryStatusRequest,
    CredentialRecoveryStatusResponse,
)
from application.get_credential_recovery_status_use_case import (
    GetCredentialRecoveryStatusUseCase,
)

router = APIRouter()

RECOVERY_REQUEST_MESSAGE = (
    "Если магазин с таким адресом существует, "
    "на него будет отправлен код подтверждения."
)


@router.post(
    "/stores/credentials/recovery",
    response_model=CredentialRecoveryRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_credential_recovery(
    data: CreateCredentialRecoveryRequest,
    use_case: CreateCredentialRecoveryRequestUseCase = Depends(  # noqa: B008
        get_create_credential_recovery_request_use_case
    ),
):
    use_case.execute(
        email=data.email,
        operation_id=data.operation_id,
    )

    return CredentialRecoveryRequestResponse(
        operation_id=data.operation_id,
        message=RECOVERY_REQUEST_MESSAGE,
    )


@router.post(
    "/stores/credentials/recovery/confirm",
    response_model=CredentialRecoveryResponse,
)
def confirm_credential_recovery(
    data: ConfirmCredentialRecoveryRequest,
    use_case: ConfirmCredentialRecoveryUseCase = Depends(  # noqa: B008
        get_confirm_credential_recovery_use_case
    ),
):
    try:
        credential = use_case.execute(
            operation_id=data.operation_id,
            code=data.code,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired confirmation code",
        ) from error

    return CredentialRecoveryResponse(
        credential_id=credential.credential_id,
        store_id=credential.store_id,
        secret_key=credential.secret_key,
        created_at=credential.created_at,
    )


@router.post(
    "/stores/credentials/recovery/status",
    response_model=CredentialRecoveryStatusResponse,
)
def get_credential_recovery_status(
    data: CredentialRecoveryStatusRequest,
    use_case: GetCredentialRecoveryStatusUseCase = Depends(  # noqa: B008
        get_credential_recovery_status_use_case
    ),
):
    result = use_case.execute(operation_id=data.operation_id)

    return CredentialRecoveryStatusResponse(status=result.status)
