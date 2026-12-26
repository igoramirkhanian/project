from enum import StrEnum


class StoreDeletionStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    EXPIRED = "expired"
    LOCKED = "locked"
