from application.dto.store_dto import StoreResponse
from domain.store import Store


def to_store_response(store: Store) -> StoreResponse:
    return StoreResponse(
        id=store.id,
        name=store.name,
        email=store.email,
        phone=store.phone,
        status=store.status,
        created_at=store.created_at,
    )
