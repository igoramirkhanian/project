from decimal import ROUND_HALF_UP, Decimal

from domain.purchase import Purchase

MONEY_PLACES = Decimal("0.01")


class DistributionLimiter:

    def __init__(self, max_percentage=Decimal("0.25")):
        self.max_percentage = max_percentage

    def apply_limits(
        self,
        purchases: list[Purchase],
        calculated_values: list[Decimal],
    ) -> list[Purchase]:

        max_allowed = [purchase.value * self.max_percentage for purchase in purchases]

        limited_values = [
            min(result, limit)
            for result, limit in zip(
                calculated_values,
                max_allowed,
            )
        ]

        excess = [
            max(Decimal(0), result - limit)
            for result, limit in zip(
                calculated_values,
                max_allowed,
            )
        ]

        remainder = sum(excess)

        remaining_capacity = [
            limit - current
            for limit, current in zip(
                max_allowed,
                limited_values,
            )
        ]

        total_capacity = sum(remaining_capacity)

        if remainder > 0 and total_capacity > 0:

            for i, capacity in enumerate(remaining_capacity):

                if capacity > 0:

                    share = remainder * capacity / total_capacity

                    limited_values[i] += share

        return [
            Purchase(
                id=purchase.id,
                client_id=purchase.client_id,
                store_id=purchase.store_id,
                value=value.quantize(
                    MONEY_PLACES,
                    rounding=ROUND_HALF_UP,
                ),
            )
            for purchase, value in zip(
                purchases,
                limited_values,
            )
        ]
