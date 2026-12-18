from typing import Protocol


class EmailPayloadCipher(Protocol):
    """Интерфейс шифрования и расшифрования содержимого электронных писем."""

    def encrypt(self, plaintext: bytes) -> str:
        """Зашифровать содержимое и вернуть текстовое представление."""
        ...

    def decrypt(self, ciphertext: str) -> bytes:
        """Расшифровать содержимое и вернуть исходные байты."""
        ...
