import hashlib
from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

from application.purchase_request_hasher import (
    create_purchase_request_hash,
)
from domain.purchase import Purchase


def make_purchase(
    store_id,
    client_id=None,
    value=Decimal("100.00"),
):
    return Purchase(
        id=uuid4(),
        client_id=client_id or uuid4(),
        store_id=store_id,
        value=value,
    )


def test_same_purchases_produce_same_hash():
    store_id = uuid4()
    purchases = [
        make_purchase(store_id),
        make_purchase(store_id),
    ]

    first_hash = create_purchase_request_hash(purchases)
    second_hash = create_purchase_request_hash(purchases)

    assert first_hash == second_hash


def test_purchase_order_does_not_change_hash():
    store_id = uuid4()
    purchases = [
        make_purchase(store_id),
        make_purchase(store_id),
        make_purchase(store_id),
    ]

    original_hash = create_purchase_request_hash(purchases)
    reordered_hash = create_purchase_request_hash(list(reversed(purchases)))

    assert original_hash == reordered_hash


def test_changed_purchase_value_changes_hash():
    store_id = uuid4()
    purchase = make_purchase(store_id)

    changed_purchase = replace(
        purchase,
        value=Decimal("200.00"),
    )

    assert create_purchase_request_hash([purchase]) != (
        create_purchase_request_hash([changed_purchase])
    )


def test_changed_client_id_changes_hash():
    store_id = uuid4()
    purchase = make_purchase(store_id)

    changed_purchase = replace(
        purchase,
        client_id=uuid4(),
    )

    assert create_purchase_request_hash([purchase]) != (
        create_purchase_request_hash([changed_purchase])
    )


def test_hash_is_sha256_hex_digest():
    purchase = make_purchase(uuid4())

    result = create_purchase_request_hash([purchase])

    assert len(result) == 64
    assert all(character in "0123456789abcdef" for character in result)


def test_hash_uses_id_field_in_canonical_payload():
    purchase = Purchase(
        id=UUID("11111111-1111-1111-1111-111111111111"),
        client_id=UUID("22222222-2222-2222-2222-222222222222"),
        store_id=UUID("33333333-3333-3333-3333-333333333333"),
        value=Decimal("100.00"),
    )

    expected_payload = (
        b'[{"client_id":"22222222-2222-2222-2222-222222222222",'
        b'"id":"11111111-1111-1111-1111-111111111111",'
        b'"value":"100.00"}]'
    )
    expected_hash = hashlib.sha256(expected_payload).hexdigest()
    assert b'"client_id"' in expected_payload

    assert create_purchase_request_hash([purchase]) == expected_hash
