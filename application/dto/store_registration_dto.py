from pydantic import BaseModel, Field


class CreateStoreRegistrationRequest(BaseModel):
    name: str
    email: str
    phone: str | None = None


class ResendStoreRegistrationConfirmationRequest(BaseModel):
    email: str


class ConfirmStoreRegistrationRequest(BaseModel):
    email: str
    code: str = Field(pattern=r"^\d{6}$")
