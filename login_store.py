import getpass
import json
import sqlite3
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request

from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
)
from infrastructure.http_client import open_without_redirects
from register_store import TIMEOUT, load_configuration


def login(base_url, email, api_key):
    request = Request(
        f"{base_url}/stores/login",
        data=json.dumps({"email": email, "api_key": api_key}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with open_without_redirects(request, timeout=TIMEOUT) as response:
            if response.status != 200:
                raise ValueError("Сервер вернул неожиданный ответ.")
            data = json.loads(response.read().decode("utf-8"))
            if not isinstance(data, dict):
                raise TypeError("Сервер вернул некорректный ответ.")
    except HTTPError as error:
        error.close()
        raise ValueError("Неверный Email или API Key.") from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("Не удалось связаться с сервером.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Сервер вернул некорректный ответ.") from None

    try:
        store_id = str(uuid.UUID(data["store_id"]))
        credential_id = str(uuid.UUID(data["credential_id"]))
    except (KeyError, ValueError, TypeError, AttributeError):
        raise ValueError("Сервер вернул некорректные данные входа.") from None

    if data.get("message") != "Вход выполнен!":
        raise ValueError("Сервер не подтвердил вход.")

    vault = EncryptedStoreCredentialVault()
    vault.save(
        store_id=store_id,
        credential_id=credential_id,
        api_key=api_key,
        base_url=base_url,
    )


def main():
    try:
        base_url = load_configuration()

        email = input("Email: ").strip()
        api_key = getpass.getpass("API Key: ")

        if not email or not api_key:
            raise ValueError("Введите Email и API Key.")

        login(base_url, email, api_key)

        print("\nВход выполнен!")

        while True:
            print("\n1. Продолжить работу")
            print("2. Выйти")

            choice = input("Выберите действие: ").strip()

            if choice == "1":
                print("Продолжение работы пока недоступно.")
            elif choice == "2":
                print("Вы вышли из системы.")
                return 0
            else:
                print("Выберите 1 или 2.")

    except (ValueError, TypeError, OSError, sqlite3.Error, KeyboardInterrupt) as error:
        print("\nВход не выполнен.")
        if not isinstance(error, KeyboardInterrupt):
            print(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
