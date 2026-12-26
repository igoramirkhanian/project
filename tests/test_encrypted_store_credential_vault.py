from contextlib import closing
from pathlib import Path

from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
    StoredStoreCredential,
)

STORE_ID = "87654321-4321-8765-4321-876543218765"
CREDENTIAL_ID = "12345678-1234-5678-1234-567812345678"
API_KEY = "test-secret-api-key"
BASE_URL = "https://example.com"


def get_credential(
    vault: EncryptedStoreCredentialVault,
    store_id: str,
) -> StoredStoreCredential:
    result = vault.get(store_id)
    assert result is not None
    return result


def test_save_and_get_credential(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)

    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)

    result = get_credential(vault, STORE_ID)

    assert result.store_id == STORE_ID
    assert result.credential_id == CREDENTIAL_ID
    assert result.api_key == API_KEY
    assert result.base_url == BASE_URL


def test_multiple_stores_are_stored_independently(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)
    second_store_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    second_credential_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)
    vault.save(
        second_store_id,
        second_credential_id,
        "second-secret",
        BASE_URL,
    )

    assert len(vault.list_stores()) == 2
    assert get_credential(vault, STORE_ID).api_key == API_KEY
    assert get_credential(vault, second_store_id).api_key == "second-secret"


def test_save_updates_only_selected_store(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)
    second_store_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    second_credential_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)
    vault.save(second_store_id, second_credential_id, "second-secret", BASE_URL)

    new_credential_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    vault.save(STORE_ID, new_credential_id, "new-secret", BASE_URL)

    assert get_credential(vault, STORE_ID).api_key == "new-secret"
    assert get_credential(vault, STORE_ID).credential_id == new_credential_id
    assert get_credential(vault, second_store_id).api_key == "second-secret"


def test_api_key_is_not_stored_as_plaintext(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)
    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)

    database_content = vault.database_path.read_bytes()

    assert API_KEY.encode() not in database_content


def test_encryption_key_is_persisted_between_instances(tmp_path: Path):
    first_vault = EncryptedStoreCredentialVault(tmp_path)
    first_vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)

    second_vault = EncryptedStoreCredentialVault(tmp_path)

    assert get_credential(second_vault, STORE_ID).api_key == API_KEY


def test_missing_store_returns_none(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)

    assert vault.get(STORE_ID) is None


def test_delete_removes_only_selected_store(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)
    second_store_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    second_credential_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)
    vault.save(
        second_store_id,
        second_credential_id,
        "second-secret",
        BASE_URL,
    )

    assert vault.delete(STORE_ID) is True
    assert vault.get(STORE_ID) is None
    assert vault.get(second_store_id) is not None


def test_delete_missing_store_returns_false(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)

    assert vault.delete(STORE_ID) is False


def test_delete_rejects_invalid_store_id(tmp_path: Path):
    vault = EncryptedStoreCredentialVault(tmp_path)

    import pytest

    with pytest.raises(ValueError):
        vault.delete("invalid-store-id")


def test_rejects_corrupted_encryption_key_file(tmp_path: Path):
    import pytest

    (tmp_path / "encryption.key").write_bytes(b"invalid-key")

    with pytest.raises(RuntimeError, match="Файл ключа шифрования повреждён"):
        EncryptedStoreCredentialVault(tmp_path)


def test_save_rejects_empty_api_key_or_base_url(tmp_path: Path):
    import pytest

    vault = EncryptedStoreCredentialVault(tmp_path)

    with pytest.raises(ValueError, match="API-ключ и адрес сервера обязательны"):
        vault.save(STORE_ID, CREDENTIAL_ID, "", BASE_URL)

    with pytest.raises(ValueError, match="API-ключ и адрес сервера обязательны"):
        vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, "")


def test_get_rejects_invalid_encrypted_token(tmp_path: Path):
    import pytest
    from cryptography.fernet import Fernet

    vault = EncryptedStoreCredentialVault(tmp_path)
    vault.save(STORE_ID, CREDENTIAL_ID, API_KEY, BASE_URL)
    vault.cipher = Fernet(Fernet.generate_key())

    with pytest.raises(RuntimeError, match="Не удалось расшифровать API-ключ магазина"):
        vault.get(STORE_ID)


def test_get_rejects_decrypted_non_utf8_api_key(tmp_path: Path):
    import sqlite3

    import pytest

    vault = EncryptedStoreCredentialVault(tmp_path)
    encrypted_key = vault.cipher.encrypt(b"\xff")

    with closing(sqlite3.connect(vault.database_path)) as connection, connection:
        connection.execute(
            """
            INSERT INTO store_credentials (
                store_id, credential_id, encrypted_api_key, base_url
            )
            VALUES (?, ?, ?, ?)
            """,
            (STORE_ID, CREDENTIAL_ID, encrypted_key, BASE_URL),
        )

    with pytest.raises(RuntimeError, match="Не удалось расшифровать API-ключ магазина"):
        vault.get(STORE_ID)
