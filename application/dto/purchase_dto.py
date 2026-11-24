from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class PurchaseRequest(BaseModel):
    id: UUID
    client_id: UUID
    value: Decimal


class RecastRequest(BaseModel):
    items: list[PurchaseRequest]


class PurchaseResponse(BaseModel):
    id: UUID
    client_id: UUID
    value: Decimal


class RecastResponse(BaseModel):
    items: list[PurchaseResponse]


class StorePurchaseResponse(BaseModel):
    id: UUID
    client_id: UUID
    value: Decimal
    accrued_amount: Decimal
    status: str


class StorePurchasesResponse(BaseModel):
    items: list[StorePurchaseResponse]
