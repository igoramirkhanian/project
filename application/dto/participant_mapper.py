# application/dto/participant_mapper.py

from application.dto.participant_dto import (
    ParticipantRequest,
    ParticipantResponse,
)
from domain.participant import Participant


def to_domain(dto: ParticipantRequest) -> Participant:

    return Participant(id=dto.id, value=dto.value)


def to_response(participant: Participant) -> ParticipantResponse:

    return ParticipantResponse(id=participant.id, value=participant.value)
