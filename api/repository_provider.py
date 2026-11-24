from pathlib import Path

from fastapi import Request

from infrastructure.sqlite_purchase_repository import (
    SQLitePurchaseRepository,
)
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository


class RepositoryProvider:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

        self._purchase_repository: SQLitePurchaseRepository | None = None
        self._store_repository: SQLiteStoreRepository | None = None
        self._store_credential_repository: SQLiteStoreCredentialRepository | None = None

    @property
    def purchase_repository(self) -> SQLitePurchaseRepository:
        if self._purchase_repository is None:
            self._purchase_repository = SQLitePurchaseRepository(self.database_path)

        return self._purchase_repository

    @property
    def store_repository(self) -> SQLiteStoreRepository:
        if self._store_repository is None:
            self._store_repository = SQLiteStoreRepository(self.database_path)

        return self._store_repository

    @property
    def store_credential_repository(
        self,
    ) -> SQLiteStoreCredentialRepository:
        if self._store_credential_repository is None:
            self._store_credential_repository = SQLiteStoreCredentialRepository(
                self.database_path
            )

        return self._store_credential_repository


def get_repository_provider(
    request: Request,
    database_path: str | Path,
) -> RepositoryProvider:
    provider = getattr(request.app.state, "repository_provider", None)
    resolved_path = Path(database_path).resolve()

    if provider is None or provider.database_path.resolve() != resolved_path:
        provider = RepositoryProvider(resolved_path)
        request.app.state.repository_provider = provider

    return provider
