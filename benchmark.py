from decimal import Decimal
from time import perf_counter
from typing import Protocol
from uuid import uuid4

from bootstrap import create_recast_service
from domain.purchase import Purchase
from infrastructure.decimal_distribution import DecimalDistributionCalculator
from infrastructure.numpy_dask_distribution import NumpyDaskDistributionCalculator


class DistributionCalculator(Protocol):
    def calculate(
        self,
        purchases: list[Purchase],
        scale_factor: Decimal,
    ) -> list[Purchase]: ...


active_calculator = create_recast_service().calculator

print(
    "\nРабочий калькулятор Recast: "
    f"{type(active_calculator).__name__}"
)

store_id = uuid4()

calculators: list[tuple[str, DistributionCalculator]] = [
    ("NumPy", NumpyDaskDistributionCalculator()),
    ("Decimal", DecimalDistributionCalculator()),
]

for size in (250_000,):
    purchases = [
        Purchase(
            id=uuid4(),
            client_id=uuid4(),
            store_id=store_id,
            value=Decimal("100.00"),
        )
        for _ in range(size)
    ]

    print(f"\nПокупок: {size:,}")

    for name, calculator in calculators:
        start = perf_counter()
        result = calculator.calculate(purchases, Decimal("0.1"))
        elapsed = perf_counter() - start

        print(
            f"{name:>8} | "
            f"Время: {elapsed:.4f} сек. | "
            f"Результатов: {len(result)}"
        )

        del result

    del purchases
