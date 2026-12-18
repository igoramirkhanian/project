from typing import Protocol


class EmailSender(Protocol):
    """Интерфейс отправки электронных писем."""

    def send(
        self,
        recipient: str,
        subject: str,
        body: str,
    ) -> None:
        """Отправить письмо указанному получателю."""
        ...
