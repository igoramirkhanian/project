import hashlib
import hmac
import secrets

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)


class HmacConfirmationChallengeProvider(ConfirmationChallengeProvider):
    """Генерация шестизначных кодов и их безопасных отпечатков."""

    CODE_LENGTH = 6
    CODE_RANGE = 10**CODE_LENGTH
    MIN_PEPPER_LENGTH = 32

    def __init__(self, pepper: str):
        if not pepper:
            raise ValueError("Confirmation code pepper must not be empty")

        pepper_bytes = pepper.encode("utf-8")

        if len(pepper_bytes) < self.MIN_PEPPER_LENGTH:
            raise ValueError("Confirmation code pepper must contain at least 32 bytes")

        self._pepper = pepper_bytes

    def generate(self) -> str:
        """Создать случайный шестизначный код."""
        return f"{secrets.randbelow(self.CODE_RANGE):06d}"

    def digest(self, value: str) -> str:
        """Получить HMAC-SHA256 отпечаток кода."""
        return hmac.new(
            self._pepper,
            value.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
