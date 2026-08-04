# domain/distribution.py

from decimal import ROUND_HALF_UP, Decimal

MONEY_PLACES = Decimal("0.01")


def to_decimal(value):
    return Decimal(str(value))


class DistributionLimiter:

    def __init__(self, max_percentage=Decimal("0.25")):
        self.max_percentage = max_percentage

    def apply_limits(self, main_list, calculated_values):

        main_list = [to_decimal(value) for value in main_list]

        calculated_values = [to_decimal(value) for value in calculated_values]

        max_allowed = [value * self.max_percentage for value in main_list]

        limited_result = [
            min(result, limit) for result, limit in zip(calculated_values, max_allowed)
        ]

        excess = [
            max(Decimal(0), result - limit)
            for result, limit in zip(calculated_values, max_allowed)
        ]

        remainder = sum(excess)

        remaining_capacity = [
            limit - current for limit, current in zip(max_allowed, limited_result)
        ]

        total_capacity = sum(remaining_capacity)

        if remainder > 0 and total_capacity > 0:

            for i, capacity in enumerate(remaining_capacity):

                if capacity > 0:

                    share = remainder * capacity / total_capacity

                    limited_result[i] += share

        return [
            value.quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)
            for value in limited_result
        ]
