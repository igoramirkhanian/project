from pydantic import BaseModel


class ConfirmStoreRegistrationRequest(BaseModel):
    token: str
