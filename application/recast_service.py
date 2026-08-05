# application/recast_service.py

from decimal import Decimal

from domain.distribution import DistributionLimiter
from domain.distribution_calculator import DistributionCalculator
from domain.participant import Participant


class RecastService:

    def __init__(
        self,
        calculator: DistributionCalculator,
        scale_factor: Decimal = Decimal("0.1"),
        max_percentage: Decimal = Decimal("0.25"),
    ):

        self.calculator = calculator

        self.scale_factor = scale_factor

        self.limiter = DistributionLimiter(max_percentage)

    def execute(
        self,
        participants: list[Participant],
    ) -> list[Participant]:

        calculated_values = self.calculator.calculate(participants)

        values = [item.value for item in calculated_values]

        return self.limiter.apply_limits(participants, values)
