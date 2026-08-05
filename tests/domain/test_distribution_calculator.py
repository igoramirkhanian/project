# tests/domain/test_distribution_calculator.py

from decimal import Decimal

from domain.participant import Participant


def test_participant_structure():

    participant = Participant(id="user_1", value=Decimal("100.00"))

    assert participant.id == "user_1"

    assert isinstance(participant.value, Decimal)
