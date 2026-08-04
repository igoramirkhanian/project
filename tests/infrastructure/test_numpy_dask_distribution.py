# tests/infrastructure/test_numpy_dask_distribution.py

from decimal import Decimal

import pytest

from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_numpy_dask_calculator():

    calculator = NumpyDaskDistributionCalculator()

    result = calculator.calculate(
        [Decimal(10), Decimal(20), Decimal(30), Decimal(40)], Decimal("0.1")
    )

    assert len(result) == 4

    assert all(isinstance(value, Decimal) for value in result)


def test_calculator_preserves_sum():

    calculator = NumpyDaskDistributionCalculator()

    source = [Decimal(10), Decimal(20), Decimal(30), Decimal(40)]

    result = calculator.calculate(source, Decimal("0.1"))

    expected = Decimal("10.00")

    assert sum(result).quantize(Decimal("0.01")) == expected


def test_calculator_rejects_small_list():

    calculator = NumpyDaskDistributionCalculator()

    with pytest.raises(ValueError):

        calculator.calculate([Decimal(10), Decimal(20), Decimal(30)], Decimal("0.1"))
