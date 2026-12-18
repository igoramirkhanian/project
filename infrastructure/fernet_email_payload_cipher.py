from cryptography.fernet import Fernet, InvalidToken

from application.email_payload_cipher import EmailPayloadCipher
from application.email_payload_decryption_error import (
    EmailPayloadDecryptionError,
)


class FernetEmailPayloadCipher(EmailPayloadCipher):
    """Шифрование содержимого электронных писем с помощью Fernet."""

    def __init__(self, key: str):
        self._fernet = Fernet(key.encode("ascii"))

    def encrypt(self, plaintext: bytes) -> str:
        """Зашифровать содержимое и вернуть текстовое представление."""
        return self._fernet.encrypt(plaintext).decode("ascii")

    def decrypt(self, ciphertext: str) -> bytes:
        """Расшифровать содержимое и вернуть исходные байты."""
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii"))
        except (InvalidToken, UnicodeEncodeError):
            raise EmailPayloadDecryptionError(
                "Unable to decrypt email payload."
            ) from None
