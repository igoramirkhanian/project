from decimal import Decimal

import numpy as np

from domain.purchase import Purchase


class NumpyDaskDistributionCalculator:

    def calculate(
        self,
        purchases: list[Purchase],
        scale_factor: Decimal = Decimal("0.1"),
    ) -> list[Purchase]:

        if len(purchases) <= 3:
            raise ValueError("Input list must have more than 3 items")

        values = np.fromiter(
            (float(purchase.value) for purchase in purchases),
            dtype=np.float64,
            count=len(purchases),
        )

        scaled_values = values * float(scale_factor)

        prefix_sums = np.cumsum(scaled_values)

        ratios = np.divide(
            scaled_values,
            prefix_sums,
            out=np.zeros_like(scaled_values),
            where=prefix_sums != 0,
        )

        result = scaled_values * np.cumsum(ratios[::-1])[::-1]

        return [
            Purchase(
                id=purchase.id,
                client_id=purchase.client_id,
                store_id=purchase.store_id,
                value=Decimal(str(value)),
            )
            for purchase, value in zip(purchases, result)
        ]
