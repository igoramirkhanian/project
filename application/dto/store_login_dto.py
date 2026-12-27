from uuid import UUID

from pydantic import BaseModel


class StoreLoginRequest(BaseModel):
    email: str
    api_key: str


class StoreLoginResponse(BaseModel):
    store_id: UUID
    credential_id: UUID
    message: str
