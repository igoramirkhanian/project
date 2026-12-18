from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.client_bonus_balance import ClientBonusBalance


def create_balance(
    balance: Decimal = Decimal("100.00"),
) -> ClientBonusBalance:
    return ClientBonusBalance(
        store_id=uuid4(),
        client_id=uuid4(),
        balance=balance,
    )


def test_balance_belongs_to_store():
    store_id = uuid4()

    balance = ClientBonusBalance(
        store_id=store_id,
        client_id=uuid4(),
        balance=Decimal("100.00"),
    )

    assert balance.store_id == store_id


def test_balance_belongs_to_client():
    client_id = uuid4()

    balance = ClientBonusBalance(
        store_id=uuid4(),
        client_id=client_id,
        balance=Decimal("100.00"),
    )

    assert balance.client_id == client_id


def test_balance_uses_decimal():
    balance = create_balance()

    assert isinstance(balance.balance, Decimal)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("0.00"),
        Decimal("100.00"),
    ],
)
def test_balance_accepts_non_negative_values(value: Decimal):
    balance = create_balance(value)

    assert balance.balance == value


def test_negative_balance_is_rejected():
    with pytest.raises(ValueError, match="^balance cannot be negative$"):
        create_balance(Decimal("-0.01"))


@pytest.mark.parametrize("value", [100.0, 100, "100.00"])
def test_non_decimal_balance_is_rejected(value: object):
    with pytest.raises(ValueError, match="^balance must be a Decimal$"):
        ClientBonusBalance(
            store_id=uuid4(),
            client_id=uuid4(),
            balance=value,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "value",
    [
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_non_finite_balance_is_rejected(value: Decimal):
    with pytest.raises(ValueError, match="^balance must be finite$"):
        create_balance(value)


def test_invalid_store_id_is_rejected():
    with pytest.raises(ValueError, match="^store_id must be a UUID$"):
        ClientBonusBalance(
            store_id="invalid",  # type: ignore[arg-type]
            client_id=uuid4(),
            balance=Decimal("100.00"),
        )


def test_invalid_client_id_is_rejected():
    with pytest.raises(ValueError, match="^client_id must be a UUID$"):
        ClientBonusBalance(
            store_id=uuid4(),
            client_id="invalid",  # type: ignore[arg-type]
            balance=Decimal("100.00"),
        )


def test_balance_has_utc_update_time():
    balance = create_balance()

    assert isinstance(balance.updated_at, datetime)
    assert balance.updated_at.tzinfo == UTC


def test_balance_is_immutable():
    balance = create_balance()

    with pytest.raises(AttributeError):
        attribute = "balance"
        setattr(balance, attribute, Decimal("200.00"))
