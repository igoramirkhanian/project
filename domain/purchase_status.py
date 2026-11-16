from enum import Enum


class PurchaseStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
