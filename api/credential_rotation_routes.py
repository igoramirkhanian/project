from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from api.credential_rotation_dependencies import (
    get_confirm_credential_rotation_use_case,
    get_create_credential_rotation_request_use_case,
)
from api.credential_rotation_status_dependencies import (
    get_credential_rotation_status_use_case,
)
from api.dependencies import get_authenticated_store_id
from application.confirm_credential_rotation_use_case import (
    ConfirmCredentialRotationUseCase,
)
from application.create_credential_rotation_request_use_case import (
    CreateCredentialRotationRequestUseCase,
)
from application.dto.credential_rotation_dto import (
    ConfirmCredentialRotationRequest,
    CreateCredentialRotationRequest,
    CredentialRotationRequestResponse,
    CredentialRotationResponse,
    CredentialRotationStatusRequest,
    CredentialRotationStatusResponse,
)
from application.get_credential_rotation_status_use_case import (
    GetCredentialRotationStatusUseCase,
)

router = APIRouter()


@router.post(
    "/stores/credentials/rotation",
    response_model=CredentialRotationRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_credential_rotation(
    data: CreateCredentialRotationRequest,
    store_id: UUID = Depends(get_authenticated_store_id),  # noqa: B008
    use_case: CreateCredentialRotationRequestUseCase = Depends(  # noqa: B008
        get_create_credential_rotation_request_use_case
    ),
):
    request = use_case.execute(
        store_id=store_id,
        operation_id=data.operation_id,
        new_key_hash=data.new_key_hash,
    )

    if request is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to create credential rotation request",
        )

    return CredentialRotationRequestResponse(
        operation_id=request.operation_id,
        expires_at=request.expires_at,
        status=request.status.value,
    )


@router.post(
    "/stores/credentials/rotation/confirm",
    response_model=CredentialRotationResponse,
)
def confirm_credential_rotation(
    data: ConfirmCredentialRotationRequest,
    use_case: ConfirmCredentialRotationUseCase = Depends(  # noqa: B008
        get_confirm_credential_rotation_use_case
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

    return CredentialRotationResponse(
        credential_id=credential.id,
        store_id=credential.store_id,
        created_at=credential.created_at,
    )


@router.post(
    "/stores/credentials/rotation/status",
    response_model=CredentialRotationStatusResponse,
)
def get_credential_rotation_status(
    data: CredentialRotationStatusRequest,
    use_case: GetCredentialRotationStatusUseCase = Depends(  # noqa: B008
        get_credential_rotation_status_use_case
    ),
):
    result = use_case.execute(
        operation_id=data.operation_id,
        new_key_hash=data.new_key_hash,
    )

    credential = result.credential

    return CredentialRotationStatusResponse(
        status=result.status,
        credential_id=credential.id if credential else None,
        store_id=credential.store_id if credential else None,
        created_at=credential.created_at if credential else None,
    )
