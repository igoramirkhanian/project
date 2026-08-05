# tests/application/test_recast_service.py

from decimal import Decimal

from application.recast_service import RecastService
from domain.participant import Participant
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)


def test_recast_service():

    calculator = NumpyDaskDistributionCalculator()

    service = RecastService(
        calculator=calculator,
        scale_factor=Decimal("0.1"),
        max_percentage=Decimal("0.25"),
    )

    participants = [
        Participant("user_1", Decimal(10)),
        Participant("user_2", Decimal(20)),
        Participant("user_3", Decimal(30)),
        Participant("user_4", Decimal(40)),
    ]

    result = service.execute(participants)

    assert len(result) == 4

    assert result[0].id == "user_1"

    assert all(item.value >= Decimal(0) for item in result)
