import pytest
from cryptography.fernet import Fernet

from application.email_payload_decryption_error import EmailPayloadDecryptionError
from infrastructure.fernet_email_payload_cipher import (
    FernetEmailPayloadCipher,
)


def test_encrypt_and_decrypt_returns_original_payload():
    key = Fernet.generate_key().decode("ascii")
    cipher = FernetEmailPayloadCipher(key)
    plaintext = b"Email confirmation message"

    encrypted = cipher.encrypt(plaintext)

    assert encrypted != plaintext.decode("ascii")
    assert cipher.decrypt(encrypted) == plaintext


def test_encrypt_produces_different_tokens_for_same_payload():
    key = Fernet.generate_key().decode("ascii")
    cipher = FernetEmailPayloadCipher(key)
    plaintext = b"Email confirmation message"

    first = cipher.encrypt(plaintext)
    second = cipher.encrypt(plaintext)

    assert first != second
    assert cipher.decrypt(first) == plaintext
    assert cipher.decrypt(second) == plaintext


def test_decrypt_rejects_token_encrypted_with_another_key():
    first_key = Fernet.generate_key().decode("ascii")
    second_key = Fernet.generate_key().decode("ascii")

    first_cipher = FernetEmailPayloadCipher(first_key)
    second_cipher = FernetEmailPayloadCipher(second_key)

    encrypted = first_cipher.encrypt(b"Secret message")

    with pytest.raises(EmailPayloadDecryptionError):
        second_cipher.decrypt(encrypted)


def test_decrypt_rejects_modified_token():
    key = Fernet.generate_key().decode("ascii")
    cipher = FernetEmailPayloadCipher(key)

    encrypted = cipher.encrypt(b"Secret message")
    modified = encrypted[:-1] + ("A" if encrypted[-1] != "A" else "B")

    with pytest.raises(EmailPayloadDecryptionError):
        cipher.decrypt(modified)


def test_constructor_rejects_invalid_key():
    with pytest.raises(ValueError):
        FernetEmailPayloadCipher("invalid-key")
