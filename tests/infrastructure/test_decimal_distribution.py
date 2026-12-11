from decimal import Decimal
from uuid import uuid4

import pytest

from domain.purchase import Purchase
from infrastructure.decimal_distribution import DecimalDistributionCalculator


def make_purchases(values: list[str]) -> list[Purchase]:
    client_id = uuid4()
    store_id = uuid4()

    return [
        Purchase(
            id=uuid4(),
            client_id=client_id,
            store_id=store_id,
            value=Decimal(value),
        )
        for value in values
    ]


def original_reflow(
    purchases: list[Purchase],
    scale_factor: Decimal,
) -> list[Decimal]:
    values = [purchase.value * scale_factor for purchase in purchases]

    prefix_sums = []
    total = Decimal(0)

    for value in values:
        total += value
        prefix_sums.append(total)

    result = [Decimal(0)] * len(values)

    for index in range(len(values)):
        for position in range(index + 1):
            result[position] += values[index] * values[position] / prefix_sums[index]

    return result


def test_matches_original_reflow_mathematics():
    purchases = make_purchases(["100", "100", "100", "100"])
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal("0.1"))

    expected = original_reflow(purchases, Decimal("0.1"))

    assert [purchase.value for purchase in result] == expected


def test_preserves_purchase_metadata_and_order():
    purchases = make_purchases(["100", "200", "300", "400"])
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal("0.1"))

    assert [purchase.id for purchase in result] == [
        purchase.id for purchase in purchases
    ]
    assert [purchase.client_id for purchase in result] == [
        purchase.client_id for purchase in purchases
    ]
    assert [purchase.store_id for purchase in result] == [
        purchase.store_id for purchase in purchases
    ]


def test_returns_decimal_values():
    purchases = make_purchases(["100", "100", "100", "100"])
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal("0.1"))

    assert all(isinstance(purchase.value, Decimal) for purchase in result)


def test_zero_scale_factor_returns_zero_values():
    purchases = make_purchases(["100", "200", "300", "400"])
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal(0))

    assert [purchase.value for purchase in result] == [
        Decimal(0),
        Decimal(0),
        Decimal(0),
        Decimal(0),
    ]


@pytest.mark.parametrize(
    "values",
    [
        [],
        ["100"],
        ["100", "200"],
        ["100", "200", "300"],
    ],
)
def test_supports_zero_to_three_purchases(values):
    purchases = make_purchases(values)
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal("0.1"))
    expected = original_reflow(purchases, Decimal("0.1"))

    tolerance = Decimal("1e-24")

    for actual, original in zip(result, expected):
        assert abs(actual.value - original) < tolerance


def test_matches_original_reflow_with_different_purchase_values():
    purchases = make_purchases(["100", "200", "300", "400"])
    calculator = DecimalDistributionCalculator()

    result = calculator.calculate(purchases, Decimal("0.1"))
    expected = original_reflow(purchases, Decimal("0.1"))

    tolerance = Decimal("1e-24")

    for actual, original in zip(result, expected):
        assert abs(actual.value - original) < tolerance
