from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.email_outbox_rate_limit_reader import (
    EmailOutboxRateLimitReader,
)
from application.email_outbox_writer import EmailOutboxWriter
from domain.email_outbox_message import EmailOutboxMessage


class EmailOutboxRepository(
    EmailOutboxWriter,
    EmailOutboxRateLimitReader,
    Protocol,
):
    """Интерфейс хранения и управления очередью электронных писем."""

    def get_by_id(self, message_id: UUID) -> EmailOutboxMessage | None:
        """Получить сообщение по идентификатору."""
        ...

    def get_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        """Получить ожидающие сообщения, для которых наступило время отправки."""
        ...

    def claim_due(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        """Атомарно захватить ожидающие сообщения для обработки Worker."""
        ...

    def get_stale_processing(
        self,
        now: datetime,
        limit: int,
    ) -> list[EmailOutboxMessage]:
        """Получить сообщения с истёкшей блокировкой обработки."""
        ...

    def update(
        self,
        message: EmailOutboxMessage,
        expected_claimed_at: datetime,
        expected_attempts: int,
    ) -> None:
        """Обновить сообщение при сохранении права обработки Worker."""
        ...

    def count_sent_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        """Посчитать успешно отправленные письма за период."""
        ...

    def get_latest_sent_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        """Получить время последней успешной отправки."""
        ...
