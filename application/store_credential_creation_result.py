from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class StoreCredentialCreationResult:
    credential_id: UUID
    store_id: UUID
    secret_key: str
    created_at: datetime
