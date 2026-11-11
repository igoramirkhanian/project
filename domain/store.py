from dataclasses import dataclass
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Store:
    id: UUID

    @classmethod
    def create(cls) -> "Store":
        return cls(id=uuid4())
