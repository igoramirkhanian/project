# tests/domain/test_distribution.py

from decimal import Decimal

from domain.distribution import DistributionLimiter
from domain.participant import Participant


def test_limit_distribution():

    limiter = DistributionLimiter(max_percentage=Decimal("0.25"))

    participants = [
        Participant("user_1", Decimal(100)),
        Participant("user_2", Decimal(100)),
        Participant("user_3", Decimal(100)),
        Participant("user_4", Decimal(100)),
    ]

    calculated = [
        Decimal(50),
        Decimal(20),
        Decimal(20),
        Decimal(10),
    ]

    result = limiter.apply_limits(participants, calculated)

    assert len(result) == 4

    assert result[0].id == "user_1"

    for participant in result:
        assert participant.value <= Decimal("25.00")
