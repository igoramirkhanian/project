from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CreateCredentialRecoveryRequest(BaseModel):
    operation_id: UUID
    email: str = Field(min_length=1, max_length=320)


class ConfirmCredentialRecoveryRequest(BaseModel):
    operation_id: UUID
    code: str = Field(pattern=r"^\d{6}$")


class CredentialRecoveryRequestResponse(BaseModel):
    operation_id: UUID
    message: str


class CredentialRecoveryResponse(BaseModel):
    credential_id: UUID
    store_id: UUID
    secret_key: str
    created_at: datetime


class CredentialRecoveryStatusRequest(BaseModel):
    operation_id: UUID


class CredentialRecoveryStatusResponse(BaseModel):
    status: str
