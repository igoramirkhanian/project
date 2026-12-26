import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request

from dotenv import dotenv_values

from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
)
from infrastructure.http_client import open_without_redirects

PROJECT_DIR = Path(__file__).resolve().parent
ENV_FILE = PROJECT_DIR / ".env"
DEFAULT_API_URL = "http://127.0.0.1:8000"
TIMEOUT = 10

PENDING_KEY = "STORE_CREDENTIAL_ROTATION_API_KEY_PENDING"
OPERATION_ID = "STORE_CREDENTIAL_ROTATION_OPERATION_ID"
REQUESTED = "STORE_CREDENTIAL_ROTATION_REQUESTED"
ROTATION_STORE_ID = "STORE_CREDENTIAL_ROTATION_STORE_ID"

ROTATION_KEYS = {
    PENDING_KEY,
    OPERATION_ID,
    REQUESTED,
    ROTATION_STORE_ID,
}


class ClientError(Exception):
    pass


def _sync_directory(directory: Path) -> bool:
    descriptor = None
    try:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        descriptor = os.open(str(directory), flags)
        os.fsync(descriptor)
        return True
    except OSError:
        return False
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass


def read_configuration():
    try:
        values = dotenv_values(ENV_FILE)
    except Exception as exc:
        raise ClientError("Не удалось прочитать настройки.") from exc

    return {
        key: value.strip() if isinstance(value, str) else ""
        for key, value in values.items()
    }


def validate_base_url(base_url):
    try:
        parsed = urlsplit(base_url)
    except ValueError:
        raise ClientError("Некорректный адрес API.") from None

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ClientError("Некорректный адрес API.")

    if parsed.scheme == "http" and parsed.hostname not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        raise ClientError("Для удалённого сервера требуется HTTPS.")

    return base_url.rstrip("/")


def load_configuration():
    values = read_configuration()
    base_url = values.get("STORE_API_BASE_URL") or DEFAULT_API_URL
    return validate_base_url(base_url)


def encode_env_value(value):
    if "\n" in value or "\r" in value:
        raise ClientError("Недопустимое значение настройки.")

    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def update_env_file(values, remove_keys=()):
    original = b""

    try:
        if ENV_FILE.exists():
            original = ENV_FILE.read_bytes()

        text = original.decode("utf-8") if original else ""
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.splitlines()

        assignments = {
            key: f"{key}={encode_env_value(value)}" for key, value in values.items()
        }
        removed = set(remove_keys)
        found = set()
        updated = []

        pattern = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")

        for line in lines:
            match = pattern.match(line)
            key = match.group(1) if match else None

            if key in removed:
                continue

            if key in assignments:
                if key not in found:
                    updated.append(assignments[key])
                    found.add(key)
            else:
                updated.append(line)

        for key, assignment in assignments.items():
            if key not in found:
                updated.append(assignment)

        content = newline.join(updated) + newline
        fd, temp_name = tempfile.mkstemp(
            prefix=".env.",
            suffix=".tmp",
            dir=str(ENV_FILE.parent),
        )

        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())

            os.replace(temp_name, ENV_FILE)
            if not _sync_directory(ENV_FILE.parent):
                print(
                    "Предупреждение: файловая система не подтвердила "
                    "синхронизацию каталога .env.",
                    file=sys.stderr,
                )
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    except (OSError, UnicodeError):
        raise ClientError("Не удалось безопасно обновить .env.") from None


def request_json(base_url, endpoint, payload, expected_status, api_key=None):
    headers = {"Content-Type": "application/json"}

    if api_key:
        headers["X-API-Key"] = api_key

    request = Request(
        f"{base_url}{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with open_without_redirects(request, timeout=TIMEOUT) as response:
            if response.status != expected_status:
                raise ClientError("Сервер вернул неожиданный статус.")
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as exc:
        if endpoint.endswith("/confirm"):
            raise ClientError(
                f"Подтверждение не принято: HTTP {exc.code}. "
                "Локальные данные сохранены для восстановления."
            ) from None

        raise ClientError(
            f"Запрос не принят: HTTP {exc.code}. " "Локальные данные сохранены."
        ) from None

    except (URLError, TimeoutError, OSError):
        raise ClientError(
            "Ответ сервера не получен. Результат операции может быть неизвестен. "
            "Не удаляйте локальные данные восстановления."
        ) from None

    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ClientError(
            "Некорректный ответ сервера. Данные восстановления сохранены."
        ) from None


def validate_response(data, expected_store_id):
    if not isinstance(data, dict):
        raise ClientError("Сервер вернул некорректные данные.")

    try:
        credential_id = str(uuid.UUID(data["credential_id"]))
        store_id = str(uuid.UUID(data["store_id"]))
    except (KeyError, ValueError, TypeError):
        raise ClientError("Некорректные идентификаторы в ответе сервера.") from None

    if store_id != expected_store_id:
        raise ClientError("Сервер вернул ID другого магазина.")

    return credential_id


def select_store(vault):
    stores = vault.list_stores()

    if not stores:
        raise ClientError("В зашифрованном хранилище нет магазинов.")

    print("\nМагазины в зашифрованном хранилище:")

    for index, store in enumerate(stores, start=1):
        print(f"{index}. Магазин {store.store_id}")

    choice = input("Выберите номер магазина: ").strip()

    if not choice.isdigit():
        raise ClientError("Нужно указать номер магазина.")

    index = int(choice)

    if index < 1 or index > len(stores):
        raise ClientError("Такого номера магазина нет.")

    return stores[index - 1].store_id


def load_store_credential(vault, store_id):
    try:
        store_id = str(uuid.UUID(store_id))
    except (ValueError, TypeError):
        raise ClientError("Некорректный ID магазина.") from None

    credential = vault.get(store_id)

    if credential is None:
        raise ClientError(
            "Ключ выбранного магазина не найден в зашифрованном хранилище."
        )

    if not credential.api_key:
        raise ClientError("В хранилище отсутствует действующий API-ключ.")

    if not credential.credential_id:
        raise ClientError("В хранилище отсутствует ID ключа.")

    try:
        uuid.UUID(credential.credential_id)
    except (ValueError, TypeError):
        raise ClientError("Некорректный ID ключа в хранилище.") from None

    base_url = validate_base_url(credential.base_url)

    return credential, base_url


def save_completed_rotation(response, pending_key, base_url, store_id, vault):
    new_credential_id = validate_response(response, store_id)

    try:
        vault.save(
            store_id=store_id,
            credential_id=new_credential_id,
            api_key=pending_key,
            base_url=base_url,
        )
    except (OSError, ValueError, RuntimeError):
        raise ClientError(
            "Новый ключ не удалось сохранить в зашифрованное хранилище. "
            "Данные незавершённой операции сохранены. Не повторяйте перевыпуск."
        ) from None

    update_env_file({}, remove_keys=ROTATION_KEYS)

    print("Перевыпуск подтверждён.")
    print("Новый ключ сохранён в зашифрованном хранилище.")
    print("Старый ключ больше не действует.")


def main():
    try:
        values = read_configuration()
        vault = EncryptedStoreCredentialVault()

        pending_key = values.get(PENDING_KEY, "")
        operation_id = values.get(OPERATION_ID, "")
        requested = values.get(REQUESTED, "").lower()
        store_id = values.get(ROTATION_STORE_ID, "")

        if not pending_key and not operation_id and not store_id:
            if requested:
                raise ClientError("Некорректное состояние операции.")

            store_id = select_store(vault)

        elif not pending_key or not operation_id or not store_id:
            raise ClientError(
                "Неполные данные незавершённой операции в .env. "
                "Не удаляйте их вручную."
            )

        try:
            store_id = str(uuid.UUID(store_id))
        except (ValueError, TypeError):
            raise ClientError("Некорректный ID магазина операции.") from None

        credential, base_url = load_store_credential(vault, store_id)

        if not credential.api_key:
            raise ClientError("Не найден действующий ключ магазина.")

        if not pending_key:
            pending_key = secrets.token_urlsafe(32)
            operation_id = str(uuid.uuid4())

            update_env_file(
                {
                    PENDING_KEY: pending_key,
                    OPERATION_ID: operation_id,
                    REQUESTED: "false",
                    ROTATION_STORE_ID: store_id,
                }
            )
            requested = "false"

        else:
            try:
                operation_id = str(uuid.UUID(operation_id))
            except ValueError:
                raise ClientError("Некорректный ID операции в .env.") from None

            if requested not in {"true", "false"}:
                raise ClientError("Некорректное состояние операции в .env.")

        new_key_hash = hashlib.sha256(pending_key.encode("utf-8")).hexdigest()

        if requested == "true":
            status_response = request_json(
                base_url,
                "/stores/credentials/rotation/status",
                {
                    "operation_id": operation_id,
                    "new_key_hash": new_key_hash,
                },
                200,
            )

            if not isinstance(status_response, dict):
                raise ClientError("Некорректный ответ о состоянии перевыпуска.")

            status = status_response.get("status")

            if status == "completed":
                save_completed_rotation(
                    status_response,
                    pending_key,
                    base_url,
                    store_id,
                    vault,
                )
                return 0

            if status in {"expired", "locked"}:
                answer = (
                    input(
                        "Предыдущая операция истекла или заблокирована. "
                        "Начать новую операцию? [y/N]: "
                    )
                    .strip()
                    .lower()
                )

                if answer not in {"y", "yes"}:
                    raise ClientError("Новая операция не начата.")

                pending_key = secrets.token_urlsafe(32)
                operation_id = str(uuid.uuid4())
                new_key_hash = hashlib.sha256(pending_key.encode("utf-8")).hexdigest()

                update_env_file(
                    {
                        PENDING_KEY: pending_key,
                        OPERATION_ID: operation_id,
                        REQUESTED: "false",
                        ROTATION_STORE_ID: store_id,
                    }
                )
                requested = "false"

            elif status == "not_found":
                requested = "false"

            elif status != "pending":
                raise ClientError("Сервер вернул неизвестный статус операции.")

        if requested != "true":
            request_json(
                base_url,
                "/stores/credentials/rotation",
                {
                    "operation_id": operation_id,
                    "new_key_hash": new_key_hash,
                },
                202,
                api_key=credential.api_key,
            )

            update_env_file({REQUESTED: "true"})

        print("Запрос перевыпуска принят или уже был принят ранее.")
        code = input("Шестизначный код из письма: ").strip()

        if not re.fullmatch(r"\d{6}", code):
            raise ClientError("Код должен состоять из шести цифр.")

        response = request_json(
            base_url,
            "/stores/credentials/rotation/confirm",
            {
                "operation_id": operation_id,
                "code": code,
            },
            200,
        )

        save_completed_rotation(
            response,
            pending_key,
            base_url,
            store_id,
            vault,
        )
        return 0

    except (ClientError, KeyboardInterrupt, EOFError) as error:
        print("\nОперация не завершена.")
        if isinstance(error, ClientError):
            print(str(error))
        print("Не удаляйте резервные данные из .env.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
