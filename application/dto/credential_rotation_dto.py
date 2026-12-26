from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CreateCredentialRotationRequest(BaseModel):
    operation_id: UUID
    new_key_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConfirmCredentialRotationRequest(BaseModel):
    operation_id: UUID
    code: str = Field(pattern=r"^\d{6}$")


class CredentialRotationRequestResponse(BaseModel):
    operation_id: UUID
    expires_at: datetime
    status: str


class CredentialRotationResponse(BaseModel):
    credential_id: UUID
    store_id: UUID
    created_at: datetime


class CredentialRotationStatusRequest(BaseModel):
    operation_id: UUID
    new_key_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class CredentialRotationStatusResponse(BaseModel):
    status: str
    credential_id: UUID | None = None
    store_id: UUID | None = None
    created_at: datetime | None = None
