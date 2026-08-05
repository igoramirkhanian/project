# domain/distribution.py

from decimal import ROUND_HALF_UP, Decimal

from domain.participant import Participant

MONEY_PLACES = Decimal("0.01")


class DistributionLimiter:

    def __init__(self, max_percentage=Decimal("0.25")):
        self.max_percentage = max_percentage

    def apply_limits(
        self,
        participants: list[Participant],
        calculated_values: list[Decimal],
    ) -> list[Participant]:

        max_allowed = [
            participant.value * self.max_percentage for participant in participants
        ]

        limited_values = [
            min(result, limit) for result, limit in zip(calculated_values, max_allowed)
        ]

        excess = [
            max(Decimal(0), result - limit)
            for result, limit in zip(calculated_values, max_allowed)
        ]

        remainder = sum(excess)

        remaining_capacity = [
            limit - current for limit, current in zip(max_allowed, limited_values)
        ]

        total_capacity = sum(remaining_capacity)

        if remainder > 0 and total_capacity > 0:

            for i, capacity in enumerate(remaining_capacity):

                if capacity > 0:

                    share = remainder * capacity / total_capacity

                    limited_values[i] += share

        return [
            Participant(
                id=participant.id,
                value=value.quantize(MONEY_PLACES, rounding=ROUND_HALF_UP),
            )
            for participant, value in zip(participants, limited_values)
        ]
