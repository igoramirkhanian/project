import hashlib
import json

from domain.purchase import Purchase


def create_purchase_request_hash(
    purchases: list[Purchase],
) -> str:
    canonical_purchases = [
        {
            "id": str(purchase.id),
            "client_id": str(purchase.client_id),
            "value": str(purchase.value),
        }
        for purchase in sorted(
            purchases,
            key=lambda item: str(item.id),
        )
    ]

    payload = json.dumps(
        canonical_purchases,
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
