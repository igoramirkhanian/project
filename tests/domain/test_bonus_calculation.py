from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from domain.bonus_calculation import BonusCalculation

VALID_HASH = "a" * 64


def create_calculation(
    idempotency_key: str | None = None,
) -> BonusCalculation:
    return BonusCalculation.create(
        store_id=uuid4(),
        idempotency_key=idempotency_key,
        request_hash=VALID_HASH,
    )


def test_create_calculation_generates_uuid():
    calculation = create_calculation()

    assert isinstance(calculation.id, UUID)


def test_calculation_belongs_to_store():
    store_id = uuid4()

    calculation = BonusCalculation.create(
        store_id=store_id,
        idempotency_key=None,
        request_hash=VALID_HASH,
    )

    assert calculation.store_id == store_id


def test_calculation_accepts_missing_idempotency_key():
    calculation = create_calculation()

    assert calculation.idempotency_key is None


def test_calculation_stores_idempotency_key():
    calculation = create_calculation("request-123")

    assert calculation.idempotency_key == "request-123"


def test_calculation_accepts_valid_sha256_hash():
    calculation = create_calculation()

    assert calculation.request_hash == VALID_HASH


@pytest.mark.parametrize(
    "request_hash",
    [
        "",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "a" * 63 + " ",
    ],
)
def test_calculation_rejects_invalid_hash(request_hash: str):
    with pytest.raises(
        ValueError,
        match="^request_hash must contain 64 hexadecimal characters$",
    ):
        BonusCalculation.create(
            store_id=uuid4(),
            idempotency_key=None,
            request_hash=request_hash,
        )


def test_calculation_rejects_invalid_id():
    with pytest.raises(ValueError, match="^id must be a UUID$"):
        BonusCalculation(
            id="invalid",  # type: ignore[arg-type]
            store_id=uuid4(),
            idempotency_key=None,
            request_hash=VALID_HASH,
        )


def test_calculation_rejects_invalid_store_id():
    with pytest.raises(ValueError, match="^store_id must be a UUID$"):
        BonusCalculation(
            id=uuid4(),
            store_id="invalid",  # type: ignore[arg-type]
            idempotency_key=None,
            request_hash=VALID_HASH,
        )


def test_calculation_rejects_invalid_idempotency_key():
    with pytest.raises(
        ValueError,
        match="^idempotency_key must be a string or None$",
    ):
        BonusCalculation(
            id=uuid4(),
            store_id=uuid4(),
            idempotency_key=123,  # type: ignore[arg-type]
            request_hash=VALID_HASH,
        )


def test_calculation_has_utc_creation_time():
    calculation = create_calculation()

    assert isinstance(calculation.created_at, datetime)
    assert calculation.created_at.tzinfo == UTC


def test_each_calculation_gets_unique_id():
    calculation_1 = create_calculation()
    calculation_2 = create_calculation()

    assert calculation_1.id != calculation_2.id


def test_calculation_is_immutable():
    calculation = create_calculation()

    with pytest.raises(AttributeError):
        attribute = "request_hash"
        setattr(calculation, attribute, "b" * 64)


def test_calculation_accepts_uppercase_sha256_hash():
    request_hash = "A" * 64

    calculation = BonusCalculation.create(
        store_id=uuid4(),
        idempotency_key=None,
        request_hash=request_hash,
    )

    assert calculation.request_hash == request_hash
