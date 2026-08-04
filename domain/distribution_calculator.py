# domain/distribution_calculator.py

from decimal import Decimal
from typing import Protocol


class DistributionCalculator(Protocol):

    def calculate(
        self, main_list: list[Decimal], scale_factor: Decimal
    ) -> list[Decimal]: ...
