from dataclasses import replace
from decimal import Decimal

from application.purchase_repository import AccrualsRepository
from domain.purchase import Purchase
from domain.purchase_status import PurchaseStatus


class ApplyAccrualsUseCase:

    def __init__(
        self,
        repository: AccrualsRepository,
        max_percentage: Decimal,
    ):
        self.repository = repository
        self.max_percentage = max_percentage

    def execute(
        self,
        calculated_purchases: list[Purchase],
    ) -> list[Purchase]:

        purchase_ids = [purchase.id for purchase in calculated_purchases]

        original_purchases = self.repository.get_by_ids(purchase_ids)

        originals_by_id = {purchase.id: purchase for purchase in original_purchases}

        updated_purchases = []

        for calculated in calculated_purchases:

            original = originals_by_id.get(calculated.id)

            if original is None:
                continue

            max_allowed = original.value * self.max_percentage

            new_accrued_amount = min(
                calculated.value,
                max_allowed,
            )

            new_status = (
                PurchaseStatus.COMPLETED
                if new_accrued_amount >= max_allowed
                else PurchaseStatus.ACTIVE
            )

            updated_purchases.append(
                replace(
                    original,
                    accrued_amount=new_accrued_amount,
                    status=new_status,
                )
            )

        self.repository.update_accruals(updated_purchases)

        return updated_purchases
