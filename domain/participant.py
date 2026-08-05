# domain/participant.py

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Participant:

    id: str
    value: Decimal
