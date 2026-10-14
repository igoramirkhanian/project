from decimal import Decimal
from typing import Protocol

from domain.purchase import Purchase


class DistributionCalculator(Protocol):

    def calculate(
        self,
        purchases: list[Purchase],
        scale_factor: Decimal,
    ) -> list[Purchase]: ...
