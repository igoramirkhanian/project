from decimal import Decimal

import numpy as np
from dask.base import compute
from dask.delayed import delayed

from domain.purchase import Purchase


class NumpyDaskDistributionCalculator:

    def calculate(
        self,
        purchases: list[Purchase],
        scale_factor: Decimal = Decimal("0.1"),
    ) -> list[Purchase]:

        if len(purchases) <= 3:
            raise ValueError("Input list must have more than 3 items")

        values = [purchase.value for purchase in purchases]

        float_list = [float(value) for value in values]

        input_array = np.array(float_list) * float(scale_factor)

        prefix_sums = np.cumsum(input_array)

        result = np.zeros_like(input_array)

        @delayed
        def process_index(index):

            total_sum = prefix_sums[index]

            sublist = input_array[: index + 1]

            if total_sum == 0:
                return np.zeros(index + 1).tolist()

            distributed = input_array[index] * (sublist / total_sum)

            return distributed.tolist()

        tasks = [process_index(i) for i in range(len(input_array))]

        distributed_values = compute(*tasks)

        for index, values in enumerate(distributed_values):

            result[: index + 1] += values

        return [
            Purchase(
                id=purchase.id,
                client_id=purchase.client_id,
                value=Decimal(str(value)),
            )
            for purchase, value in zip(
                purchases,
                result.tolist(),
            )
        ]
