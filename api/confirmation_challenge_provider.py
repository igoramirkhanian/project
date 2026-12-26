import os

from application.confirmation_challenge_provider import (
    ConfirmationChallengeProvider,
)
from infrastructure.hmac_confirmation_challenge_provider import (
    HmacConfirmationChallengeProvider,
)


def get_confirmation_challenge_provider() -> ConfirmationChallengeProvider:
    """Создать провайдер подтверждения из переменной окружения."""
    pepper = os.getenv("REGISTRATION_CODE_PEPPER")

    if not pepper:
        raise RuntimeError("REGISTRATION_CODE_PEPPER is not configured")

    try:
        return HmacConfirmationChallengeProvider(pepper)
    except (ValueError, UnicodeEncodeError):
        raise RuntimeError("REGISTRATION_CODE_PEPPER is invalid") from None
