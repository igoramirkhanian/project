import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken


@dataclass(frozen=True)
class StoredStoreCredential:
    store_id: str
    credential_id: str
    api_key: str
    base_url: str


@dataclass(frozen=True)
class StoredStore:
    store_id: str
    credential_id: str
    base_url: str


class EncryptedStoreCredentialVault:
    def __init__(self, storage_dir: Path | None = None):
        self.directory = storage_dir or Path.home() / ".store_manager"
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)

        self.database_path = self.directory / "store_credentials.db"
        self.key_path = self.directory / "encryption.key"
        self.cipher = Fernet(self._load_or_create_key())

        self._initialize_database()

    def _load_or_create_key(self) -> bytes:
        key = Fernet.generate_key()

        try:
            descriptor = os.open(
                self.key_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError:
            key = self.key_path.read_bytes()
        else:
            with os.fdopen(descriptor, "wb") as file:
                file.write(key)
                file.flush()
                os.fsync(file.fileno())

        os.chmod(self.key_path, 0o600)

        try:
            Fernet(key)
        except (ValueError, TypeError):
            raise RuntimeError("Файл ключа шифрования повреждён.") from None

        return key

    def _connect(self) -> sqlite3.Connection:
        previous_umask = os.umask(0o077)
        try:
            connection = sqlite3.connect(self.database_path)
        finally:
            os.umask(previous_umask)

        os.chmod(self.database_path, 0o600)
        return connection

    def _initialize_database(self) -> None:
        connection = self._connect()
        try:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS store_credentials (
                    store_id TEXT PRIMARY KEY,
                    credential_id TEXT NOT NULL,
                    encrypted_api_key BLOB NOT NULL,
                    base_url TEXT NOT NULL
                )
                """)
            connection.execute("PRAGMA secure_delete = ON")
            connection.commit()
        finally:
            connection.close()

    def save(
        self,
        store_id: str,
        credential_id: str,
        api_key: str,
        base_url: str,
    ) -> None:
        store_id = str(UUID(store_id))
        credential_id = str(UUID(credential_id))

        if not api_key or not base_url:
            raise ValueError("API-ключ и адрес сервера обязательны.")

        encrypted_key = self.cipher.encrypt(api_key.encode("utf-8"))

        connection = self._connect()
        try:
            connection.execute(
                """
                INSERT INTO store_credentials (
                    store_id, credential_id, encrypted_api_key, base_url
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(store_id) DO UPDATE SET
                    credential_id = excluded.credential_id,
                    encrypted_api_key = excluded.encrypted_api_key,
                    base_url = excluded.base_url
                """,
                (store_id, credential_id, encrypted_key, base_url),
            )
            connection.commit()
        finally:
            connection.close()

    def get(self, store_id: str) -> StoredStoreCredential | None:
        store_id = str(UUID(store_id))
        connection = self._connect()
        try:
            row = connection.execute(
                """
                SELECT store_id, credential_id, encrypted_api_key, base_url
                FROM store_credentials
                WHERE store_id = ?
                """,
                (store_id,),
            ).fetchone()
        finally:
            connection.close()

        if row is None:
            return None

        try:
            api_key = self.cipher.decrypt(row[2]).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError):
            raise RuntimeError("Не удалось расшифровать API-ключ магазина.") from None

        return StoredStoreCredential(
            store_id=row[0],
            credential_id=row[1],
            api_key=api_key,
            base_url=row[3],
        )

    def list_stores(self) -> list[StoredStore]:
        connection = self._connect()
        try:
            rows = connection.execute("""
                SELECT store_id, credential_id, base_url
                FROM store_credentials
                ORDER BY store_id
                """).fetchall()
        finally:
            connection.close()

        return [
            StoredStore(
                store_id=row[0],
                credential_id=row[1],
                base_url=row[2],
            )
            for row in rows
        ]

    def delete(self, store_id: str) -> bool:
        store_id = str(UUID(store_id))

        connection = self._connect()
        try:
            connection.execute("PRAGMA secure_delete = ON")
            cursor = connection.execute(
                """
                DELETE FROM store_credentials
                WHERE store_id = ?
                """,
                (store_id,),
            )
            connection.commit()
            return cursor.rowcount > 0
        finally:
            connection.close()
