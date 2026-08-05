# tests/application/test_participant_dto.py

from decimal import Decimal

from application.dto.participant_dto import (
    ParticipantRequest,
    ParticipantResponse,
    RecastRequest,
    RecastResponse,
)


def test_participant_request_dto():

    dto = ParticipantRequest(id="user_1", value=Decimal("100.00"))

    assert dto.id == "user_1"

    assert dto.value == Decimal("100.00")


def test_recast_request_dto():

    request = RecastRequest(
        items=[ParticipantRequest(id="user_1", value=Decimal("50.00"))]
    )

    assert len(request.items) == 1

    assert request.items[0].id == "user_1"


def test_participant_response_dto():

    response = ParticipantResponse(id="user_2", value=Decimal("25.00"))

    assert response.id == "user_2"

    assert response.value == Decimal("25.00")


def test_recast_response_dto():

    response = RecastResponse(
        items=[ParticipantResponse(id="user_3", value=Decimal("10.00"))]
    )

    assert len(response.items) == 1

    assert response.items[0].value == Decimal("10.00")
