from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class StoreCredentialResponse(BaseModel):
    credential_id: UUID
    store_id: UUID
    secret_key: str
    created_at: datetime
