from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from domain.store_status import StoreStatus


class StoreRequest(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None


class ChangeStoreStatusRequest(BaseModel):
    status: StoreStatus


class StoreResponse(BaseModel):
    id: UUID
    name: str
    email: str | None
    phone: str | None
    status: StoreStatus
    created_at: datetime
