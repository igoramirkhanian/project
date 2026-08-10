from dataclasses import dataclass
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Client:
    id: UUID

    @classmethod
    def create(cls) -> "Client":
        return cls(id=uuid4())
