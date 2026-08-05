# tests/application/test_participant_mapper.py

from decimal import Decimal

from application.dto.participant_dto import (
    ParticipantRequest,
)
from application.dto.participant_mapper import (
    to_domain,
    to_response,
)
from domain.participant import Participant


def test_to_domain_mapper():

    dto = ParticipantRequest(id="user_1", value=Decimal("100.00"))

    participant = to_domain(dto)

    assert isinstance(participant, Participant)

    assert participant.id == "user_1"

    assert participant.value == Decimal("100.00")


def test_to_response_mapper():

    participant = Participant(id="user_2", value=Decimal("200.00"))

    response = to_response(participant)

    assert response.id == "user_2"

    assert response.value == Decimal("200.00")
