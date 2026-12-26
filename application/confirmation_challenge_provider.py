from typing import Protocol


class ConfirmationChallengeProvider(Protocol):
    """Интерфейс создания и проверки подтверждающих значений."""

    def generate(self) -> str:
        """Создать новое подтверждающее значение."""
        ...

    def digest(self, value: str) -> str:
        """Получить безопасный отпечаток подтверждающего значения."""
        ...
