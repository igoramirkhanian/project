import json
import os
import re
import subprocess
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

OPERATION_ID = "STORE_CREDENTIAL_RECOVERY_OPERATION_ID"
REQUESTED = "STORE_CREDENTIAL_RECOVERY_REQUESTED"
RECOVERY_KEYS = {
    "STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING",
    OPERATION_ID,
    REQUESTED,
}


class ClientError(Exception):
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


def load_configuration():
    values = read_configuration()
    base_url = values.get("STORE_API_BASE_URL") or DEFAULT_API_URL

    try:
        parsed = urlsplit(base_url)
    except ValueError:
        raise ClientError("Некорректный STORE_API_BASE_URL.") from None

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ClientError("Некорректный STORE_API_BASE_URL.")

    if parsed.scheme == "http" and parsed.hostname not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        raise ClientError("Для удалённого сервера требуется HTTPS.")

    return base_url.rstrip("/")


def encode_env_value(value):
    if "\n" in value or "\r" in value:
        raise ClientError("Недопустимое значение настройки.")

    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _sync_directory(directory):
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
            with os.fdopen(
                fd,
                "w",
                encoding="utf-8",
                newline="",
            ) as file:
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


def request_json(base_url, endpoint, payload, expected_status):
    request = Request(
        f"{base_url}{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with open_without_redirects(request, timeout=TIMEOUT) as response:
            if response.status != expected_status:
                raise ClientError("Сервер вернул неожиданный статус.")
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as exc:
        if endpoint.endswith("/confirm"):
            raise ClientError("Подтверждение не принято. Проверьте код.") from None

        raise ClientError(f"Запрос не принят: HTTP {exc.code}.") from None

    except (URLError, TimeoutError, OSError):
        raise ClientError(
            "Ответ сервера не получен. Результат операции неизвестен. "
            "Идентификатор операции сохранён в .env. "
            "При следующем запуске будет проверен её статус."
        ) from None

    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ClientError(
            "Некорректный ответ сервера. "
            "При следующем запуске будет проверен статус операции."
        ) from None


def validate_response(data):
    if not isinstance(data, dict):
        raise ClientError("Сервер вернул некорректные данные.")

    try:
        credential_id = str(uuid.UUID(data["credential_id"]))
        store_id = str(uuid.UUID(data["store_id"]))
    except (KeyError, ValueError, TypeError):
        raise ClientError("Некорректные идентификаторы в ответе сервера.") from None

    secret_key = data.get("secret_key")
    if not isinstance(secret_key, str) or not secret_key:
        raise ClientError("Сервер не вернул новый API Key.")

    return credential_id, store_id, secret_key


def save_completed_recovery(response, base_url, vault):
    credential_id, store_id, secret_key = validate_response(response)

    try:
        vault.save(
            store_id=store_id,
            credential_id=credential_id,
            api_key=secret_key,
            base_url=base_url,
        )
    except (OSError, ValueError, RuntimeError):
        raise ClientError(
            "Новый ключ не удалось сохранить в зашифрованное хранилище. "
            "Данные незавершённой операции сохранены. "
            "Не повторяйте восстановление."
        ) from None

    update_env_file({}, remove_keys=RECOVERY_KEYS)

    print()
    print("Восстановление подтверждено.")
    print("Новый ключ сохранён в зашифрованном хранилище.")
    print(f"Новый API Key: {secret_key}")
    print("Старый ключ отозван.")

    return 0


def create_new_operation():
    operation_id = str(uuid.uuid4())

    update_env_file(
        {
            OPERATION_ID: operation_id,
            REQUESTED: "false",
        },
        remove_keys={"STORE_CREDENTIAL_RECOVERY_API_KEY_PENDING"},
    )

    return operation_id


def ask_to_start_new_operation(message):
    answer = input(f"{message} Начать новую операцию? [y/N]: ")
    return answer.strip().lower() in {"y", "yes"}


def send_recovery_request(base_url, operation_id):
    email = input("Email, зарегистрированный у магазина: ").strip()

    if not email:
        raise ClientError("Email не может быть пустым.")

    request_json(
        base_url,
        "/stores/credentials/recovery",
        {
            "operation_id": operation_id,
            "email": email,
        },
        202,
    )

    update_env_file({REQUESTED: "true"})


def main():
    try:
        base_url = load_configuration()
        values = read_configuration()
        vault = EncryptedStoreCredentialVault()

        operation_id = values.get(OPERATION_ID, "")
        requested = values.get(REQUESTED, "").lower()

        if bool(operation_id) != bool(requested):
            raise ClientError("Неполное состояние операции восстановления в .env.")

        if operation_id:
            try:
                operation_id = str(uuid.UUID(operation_id))
            except ValueError:
                raise ClientError("Некорректный ID операции в .env.") from None

            if requested not in {"true", "false"}:
                raise ClientError("Некорректное состояние операции в .env.")

            if requested == "true":
                status_response = request_json(
                    base_url,
                    "/stores/credentials/recovery/status",
                    {"operation_id": operation_id},
                    200,
                )

                if not isinstance(status_response, dict):
                    raise ClientError("Некорректный ответ о состоянии операции.")

                status = status_response.get("status")

                if status == "completed":
                    if not ask_to_start_new_operation(
                        "Предыдущая операция завершена, "
                        "но секретный ключ повторно получить нельзя."
                    ):
                        raise ClientError(
                            "Новая операция не начата. "
                            "Старый секрет восстановить невозможно."
                        )

                    operation_id = create_new_operation()
                    requested = "false"

                elif status in {"expired", "locked", "not_found"}:
                    if not ask_to_start_new_operation(
                        "Предыдущая операция истекла, заблокирована " "или не найдена."
                    ):
                        raise ClientError("Новая операция не начата.")

                    operation_id = create_new_operation()
                    requested = "false"

                elif status == "pending":
                    print("Найдена ожидающая операция восстановления.")

                else:
                    raise ClientError("Неизвестный статус операции.")

        else:
            operation_id = create_new_operation()
            requested = "false"

        if requested != "true":
            send_recovery_request(base_url, operation_id)

        subprocess.run(
            [sys.executable, str(PROJECT_DIR / "run_email_worker.py")],
            cwd=PROJECT_DIR,
            check=True,
        )

        print(
            "Если магазин с таким email существует, "
            "на него отправлен код подтверждения."
        )

        code = input("Шестизначный код из письма: ").strip()

        if not re.fullmatch(r"\d{6}", code):
            raise ClientError("Код должен состоять из шести цифр.")

        response = request_json(
            base_url,
            "/stores/credentials/recovery/confirm",
            {
                "operation_id": operation_id,
                "code": code,
            },
            200,
        )

        return save_completed_recovery(response, base_url, vault)

    except (ClientError, KeyboardInterrupt, EOFError) as error:
        print("\nОперация не завершена.")
        if isinstance(error, ClientError):
            print(str(error))
        print("Идентификатор операции сохранён в .env, " "если запрос уже был создан.")
        return 1

    except subprocess.CalledProcessError:
        print("\nНе удалось выполнить Email Worker.")
        print("Повторите запуск CLI для продолжения операции.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
