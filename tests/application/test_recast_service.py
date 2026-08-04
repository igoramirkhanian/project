# tests/application/test_recast_service.py

from decimal import Decimal

from application.recast_service import RecastService
from infrastructure.numpy_dask_distribution import NumpyDaskDistributionCalculator


def test_recast_service():

    calculator = NumpyDaskDistributionCalculator()

    service = RecastService(
        calculator=calculator,
        scale_factor=Decimal("0.1"),
        max_percentage=Decimal("0.25"),
    )

    result = service.execute([Decimal(10), Decimal(20), Decimal(30), Decimal(40)])

    assert len(result) == 4

    assert all(value >= Decimal(0) for value in result)
