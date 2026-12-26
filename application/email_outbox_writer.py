from typing import Protocol

from domain.email_outbox_message import EmailOutboxMessage


class EmailOutboxWriter(Protocol):
    """Интерфейс добавления писем в очередь."""

    def save(self, message: EmailOutboxMessage) -> None:
        """Добавить новое сообщение в очередь."""
        ...
