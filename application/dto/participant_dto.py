# application/dto/participant_dto.py

from decimal import Decimal

from pydantic import BaseModel


class ParticipantRequest(BaseModel):

    id: str
    value: Decimal


class RecastRequest(BaseModel):

    items: list[ParticipantRequest]


class ParticipantResponse(BaseModel):

    id: str
    value: Decimal


class RecastResponse(BaseModel):

    items: list[ParticipantResponse]
