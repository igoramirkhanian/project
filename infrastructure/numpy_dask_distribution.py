# infrastructure/numpy_dask_distribution.py

from decimal import Decimal

import numpy as np
from dask.base import compute
from dask.delayed import delayed

from domain.participant import Participant


class NumpyDaskDistributionCalculator:

    def calculate(
        self,
        participants: list[Participant],
        scale_factor: Decimal = Decimal("0.1"),
    ) -> list[Participant]:

        if len(participants) <= 3:
            raise ValueError("Input list must have more than 3 items")

        values = [participant.value for participant in participants]

        float_list = [float(value) for value in values]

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

        distributed_values = compute(*tasks)

        for index, values in enumerate(distributed_values):

            result[: index + 1] += values

        return [
            Participant(id=participant.id, value=Decimal(str(value)))
            for participant, value in zip(participants, result.tolist())
        ]
