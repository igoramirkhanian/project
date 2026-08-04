# application/recast_service.py

from decimal import Decimal

from domain.distribution import DistributionLimiter
from domain.distribution_calculator import DistributionCalculator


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

    def execute(self, main_list: list[Decimal]) -> list[Decimal]:

        calculated_values = self.calculator.calculate(main_list, self.scale_factor)

        return self.limiter.apply_limits(main_list, calculated_values)
