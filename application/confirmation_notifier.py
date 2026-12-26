from typing import Protocol


class ConfirmationNotifier(Protocol):
    """Канал отправки кода подтверждения."""

    def send(self, destination: str, code: str) -> None:
        """Передать код получателю."""
        ...
