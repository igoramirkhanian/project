from enum import StrEnum


class CredentialRotationStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    EXPIRED = "expired"
    LOCKED = "locked"
