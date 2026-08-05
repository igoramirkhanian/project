# tests/infrastructure/test_numpy_dask_distribution.py

from decimal import Decimal

import pytest

from domain.participant import Participant
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_numpy_dask_calculator():

    calculator = NumpyDaskDistributionCalculator()

    participants = [
        Participant("1", Decimal(10)),
        Participant("2", Decimal(20)),
        Participant("3", Decimal(30)),
        Participant("4", Decimal(40)),
    ]

    result = calculator.calculate(participants, Decimal("0.1"))

    assert len(result) == 4

    assert all(isinstance(item, Participant) for item in result)


def test_calculator_preserves_ids():

    calculator = NumpyDaskDistributionCalculator()

    participants = [
        Participant("user_1", Decimal(10)),
        Participant("user_2", Decimal(20)),
        Participant("user_3", Decimal(30)),
        Participant("user_4", Decimal(40)),
    ]

    result = calculator.calculate(participants)

    assert result[0].id == "user_1"
    assert result[3].id == "user_4"


def test_calculator_rejects_small_list():

    calculator = NumpyDaskDistributionCalculator()

    participants = [
        Participant("1", Decimal(10)),
        Participant("2", Decimal(20)),
        Participant("3", Decimal(30)),
    ]

    with pytest.raises(ValueError):

        calculator.calculate(participants)
