from uuid import UUID

from application.dto.purchase_dto import (
    PurchaseRequest,
    PurchaseResponse,
    StorePurchaseResponse,
)
from domain.purchase import Purchase


def to_domain(
    dto: PurchaseRequest,
    store_id: UUID,
) -> Purchase:
    return Purchase(
        id=dto.id,
        client_id=dto.client_id,
        store_id=store_id,
        value=dto.value,
    )


def to_response(purchase: Purchase) -> PurchaseResponse:
    return PurchaseResponse(
        id=purchase.id,
        client_id=purchase.client_id,
        value=purchase.value,
    )


def to_store_purchase_response(
    purchase: Purchase,
) -> StorePurchaseResponse:
    return StorePurchaseResponse(
        id=purchase.id,
        client_id=purchase.client_id,
        value=purchase.value,
        accrued_amount=purchase.accrued_amount,
        status=purchase.status.value,
    )
