# tests/domain/test_participant.py

from decimal import Decimal

from domain.participant import Participant


def test_create_participant():

    participant = Participant(id="user_1", value=Decimal("100.00"))

    assert participant.id == "user_1"

    assert participant.value == Decimal("100.00")
