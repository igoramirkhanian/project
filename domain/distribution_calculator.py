# domain/distribution_calculator.py

from typing import Protocol

from domain.participant import Participant


class DistributionCalculator(Protocol):

    def calculate(
        self,
        participants: list[Participant],
    ) -> list[Participant]: ...
