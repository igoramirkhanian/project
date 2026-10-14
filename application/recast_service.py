from decimal import Decimal

from domain.distribution import DistributionLimiter
from domain.distribution_calculator import DistributionCalculator
from domain.purchase import Purchase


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
        purchases: list[Purchase],
    ) -> list[Purchase]:

        calculated_purchases = self.calculator.calculate(
            purchases,
            scale_factor=self.scale_factor,
        )

        calculated_values = [purchase.value for purchase in calculated_purchases]

        return self.limiter.apply_limits(
            purchases,
            calculated_values,
        )
