# tests/domain/test_distribution.py

from decimal import Decimal

from domain.distribution import DistributionLimiter


def test_limit_distribution():

    limiter = DistributionLimiter(max_percentage=Decimal("0.25"))

    result = limiter.apply_limits(
        [Decimal(100), Decimal(100), Decimal(100), Decimal(100)],
        [Decimal(50), Decimal(20), Decimal(20), Decimal(10)],
    )

    assert len(result) == 4

    for value in result:
        assert value <= Decimal("25.00")
