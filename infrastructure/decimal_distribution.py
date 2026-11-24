from decimal import Decimal

from domain.purchase import Purchase


class DecimalDistributionCalculator:
    def calculate(
        self,
        purchases: list[Purchase],
        scale_factor: Decimal,
    ) -> list[Purchase]:
        if len(purchases) <= 3:
            raise ValueError("Input list must have more than 3 items")

        if scale_factor == 0:
            return [
                Purchase(
                    id=purchase.id,
                    client_id=purchase.client_id,
                    store_id=purchase.store_id,
                    value=Decimal(0),
                    accrued_amount=purchase.accrued_amount,
                    status=purchase.status,
                )
                for purchase in purchases
            ]

        values = [purchase.value * scale_factor for purchase in purchases]

        prefix_sums: list[Decimal] = []
        total = Decimal(0)

        for value in values:
            total += value
            prefix_sums.append(total)

        ratios = [
            value / prefix if prefix != 0 else Decimal(0)
            for value, prefix in zip(values, prefix_sums)
        ]

        result = [Decimal(0)] * len(values)
        suffix_sum = Decimal(0)

        for index in range(len(values) - 1, -1, -1):
            suffix_sum += ratios[index]
            result[index] = values[index] * suffix_sum

        return [
            Purchase(
                id=purchase.id,
                client_id=purchase.client_id,
                store_id=purchase.store_id,
                value=value,
                accrued_amount=purchase.accrued_amount,
                status=purchase.status,
            )
            for purchase, value in zip(purchases, result)
        ]
