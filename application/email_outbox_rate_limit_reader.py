from datetime import datetime
from typing import Protocol


class EmailOutboxRateLimitReader(Protocol):
    """Интерфейс чтения данных для ограничения отправки писем."""

    def get_latest_created_at(
        self,
        recipient_email: str,
    ) -> datetime | None:
        """Получить время создания последнего письма."""
        ...

    def count_created_since(
        self,
        recipient_email: str,
        since: datetime,
    ) -> int:
        """Посчитать созданные письма за период."""
        ...
