from contextlib import AbstractContextManager
from typing import Protocol


class UnitOfWork(Protocol):
    @property
    def connection(self) -> object | None: ...

    def transaction(self) -> AbstractContextManager[object]: ...
