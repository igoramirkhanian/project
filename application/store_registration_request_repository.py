from typing import Protocol
from uuid import UUID

from domain.store_registration_request import StoreRegistrationRequest


class StoreRegistrationRequestRepository(Protocol):
    """Интерфейс хранения заявок на регистрацию магазинов."""

    def save(self, request: StoreRegistrationRequest) -> None:
        """Сохранить новую заявку."""
        ...

    def get_by_id(
        self,
        request_id: UUID,
    ) -> StoreRegistrationRequest | None:
        """Найти заявку по её идентификатору."""
        ...

    def get_pending_by_email(
        self,
        email: str,
    ) -> StoreRegistrationRequest | None:
        """Найти незавершённую заявку по нормализованному email."""
        ...

    def get_by_token_hash(
        self,
        token_hash: str,
    ) -> StoreRegistrationRequest | None:
        """Найти заявку по хешу токена подтверждения."""
        ...

    def update(self, request: StoreRegistrationRequest) -> None:
        """Обновить существующую заявку."""
        ...
