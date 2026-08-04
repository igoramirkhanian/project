# infrastructure/numpy_dask_distribution.py

from decimal import Decimal

import numpy as np
from dask import compute, delayed


class NumpyDaskDistributionCalculator:

    def calculate(
        self, main_list: list[Decimal], scale_factor: Decimal = Decimal("0.1")
    ) -> list[Decimal]:

        if len(main_list) <= 3:
            raise ValueError("Input list must have more than 3 items")

        float_list = [float(value) for value in main_list]

        input_array = np.array(float_list) * float(scale_factor)

        prefix_sums = np.cumsum(input_array)

        result = np.zeros_like(input_array)

        @delayed
        def process_index(index):

            total_sum = prefix_sums[index]

            sublist = input_array[: index + 1]

            distributed = input_array[index] * (sublist / total_sum)

            return distributed.tolist()

        tasks = [process_index(i) for i in range(len(input_array))]

        distributed_values_list = compute(*tasks)

        for index, values in enumerate(distributed_values_list):
            result[: index + 1] += values

        return [Decimal(str(value)) for value in result.tolist()]
