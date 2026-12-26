from enum import StrEnum


class CredentialRecoveryStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    EXPIRED = "expired"
    LOCKED = "locked"
