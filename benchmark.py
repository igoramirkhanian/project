from decimal import Decimal
from time import perf_counter
from uuid import uuid4

from domain.purchase import Purchase
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)

calculator = NumpyDaskDistributionCalculator()
store_id = uuid4()

for size in (1_000, 10_000, 100_000):
    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(size)
    ]

    start = perf_counter()
    result = calculator.calculate(purchases)
    elapsed = perf_counter() - start

    print(
        f"Покупок: {size:>7} | "
        f"Время: {elapsed:.4f} сек. | "
        f"Результатов: {len(result)}"
    )
