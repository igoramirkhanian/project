import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request

from infrastructure.encrypted_store_credential_vault import (
    EncryptedStoreCredentialVault,
)
from infrastructure.http_client import open_without_redirects

PROJECT_DIR = Path(__file__).resolve().parent
ENV_FILE = PROJECT_DIR / ".env"
DEFAULT_API_URL = "http://127.0.0.1:8000"
TIMEOUT = 10


class ClientError(Exception):
    pass


def load_configuration():
    try:
        from dotenv import load_dotenv

        if ENV_FILE is not None:
            load_dotenv(ENV_FILE)
    except Exception as exc:
        raise ClientError("Не удалось прочитать настройки окружения.") from exc

    base_url = os.environ.get("STORE_API_BASE_URL", DEFAULT_API_URL).strip()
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


def request_json(base_url, endpoint, payload, expected_status, method="POST"):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{base_url}{endpoint}",
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )

    try:
        # load_configuration restricts the server URL to HTTP(S).
        with open_without_redirects(request, timeout=TIMEOUT) as response:
            if response.status != expected_status:
                raise ClientError("Сервер вернул неожиданный статус ответа.")
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            if endpoint.endswith("/confirm"):
                if exc.code == 400:
                    raise ClientError(
                        "Код неверный, просрочен или заявка недоступна."
                    ) from None
                raise ClientError(f"Ошибка подтверждения: HTTP {exc.code}.") from None

            if endpoint == "/stores/registration" and exc.code == 409:
                raise ClientError(
                    "Этот email уже используется. Укажите другой email."
                ) from None

            raise ClientError(f"Ошибка запроса регистрации: HTTP {exc.code}.") from None
        finally:
            exc.close()
    except (URLError, TimeoutError, OSError):
        if endpoint.endswith("/confirm"):
            raise ClientError(
                "Не удалось получить ответ при подтверждении. "
                "Результат операции неизвестен. Не запускайте регистрацию повторно."
            ) from None
        raise ClientError(
            "Не удалось связаться с сервером регистрации. "
            "Проверьте соединение и состояние заявки."
        ) from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ClientError(
            "Сервер вернул некорректный ответ. " "Не запускайте регистрацию повторно."
        ) from None


def encode_env_value(value):
    if "\n" in value or "\r" in value:
        raise ClientError("Недопустимое значение настройки.")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def update_env_file(values):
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
        found = set()
        updated = []

        pattern = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")

        for line in lines:
            match = pattern.match(line)
            key = match.group(1) if match else None

            if key in assignments:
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
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as temp_file:
                temp_file.write(content)
                temp_file.flush()
                os.fsync(temp_file.fileno())

            os.replace(temp_name, ENV_FILE)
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

    except (OSError, UnicodeError, ClientError):
        raise ClientError("Не удалось безопасно сохранить настройки в .env.") from None


def validate_credential(data):
    if not isinstance(data, dict):
        raise ClientError("Сервер вернул некорректные данные.")

    try:
        credential_id = str(uuid.UUID(data["credential_id"]))
        store_id = str(uuid.UUID(data["store_id"]))
        secret_key = data["secret_key"]
        created_at = data["created_at"]
    except (KeyError, ValueError, TypeError):
        raise ClientError(
            "Ответ сервера не содержит корректные данные ключа. "
            "Не запускайте регистрацию повторно."
        ) from None

    if not isinstance(secret_key, str) or not secret_key.strip():
        raise ClientError("Сервер не выдал действительный API-ключ.")

    if not isinstance(created_at, str) or not created_at.strip():
        raise ClientError("Ответ сервера неполный.")

    return credential_id, store_id, secret_key


def main():
    try:
        base_url = load_configuration()

        from dotenv import dotenv_values

        settings = dotenv_values(ENV_FILE) if ENV_FILE is not None else {}
        request_id = settings.get("STORE_REGISTRATION_REQUEST_ID")
        email = None

        if request_id:
            try:
                request_id = str(uuid.UUID(request_id))
            except (ValueError, TypeError, AttributeError):
                raise ClientError(
                    "Сохранённый идентификатор заявки некорректен. "
                    "Проверьте настройки .env."
                ) from None

            status_data = request_json(
                base_url,
                f"/stores/registration/{request_id}/status",
                None,
                200,
                method="GET",
            )
            registration_status = (
                status_data.get("status") if isinstance(status_data, dict) else None
            )

            if registration_status == "verified":
                raise ClientError(
                    "Заявка уже подтверждена. "
                    "Для получения API Key используйте восстановление."
                )

            if registration_status in ("expired", "not_found"):
                print("Старая заявка больше не найдена.")
                print("Можно зарегистрировать новый магазин.")
                update_env_file({"STORE_REGISTRATION_REQUEST_ID": ""})
                request_id = None

            if registration_status == "pending":
                print("Найдена незавершённая регистрация. Продолжаем её.")
                email = input("Email, указанный при регистрации: ").strip()
                if "@" not in email or len(email) > 254:
                    raise ClientError("Проверьте правильность email.")

                request_json(
                    base_url,
                    "/stores/registration/resend",
                    {"email": email},
                    202,
                )
            elif registration_status not in ("expired", "not_found"):
                raise ClientError("Сервер вернул неизвестный статус заявки.")
        if not request_id:
            print("Регистрация нового магазина")
            name = input("Название магазина: ").strip()
            email = input("Электронная почта: ").strip()
            phone = input("Телефон (можно оставить пустым): ").strip()

            if not name or not email:
                raise ClientError("Название магазина и email обязательны.")

            if "@" not in email or len(email) > 254:
                raise ClientError("Проверьте правильность email.")

            registration = request_json(
                base_url,
                "/stores/registration",
                {
                    "name": name,
                    "email": email,
                    "phone": phone or None,
                },
                202,
            )

            request_id = (
                registration.get("request_id")
                if isinstance(registration, dict)
                else None
            )
            try:
                request_id = str(uuid.UUID(request_id))
            except (ValueError, TypeError, AttributeError):
                raise ClientError(
                    "Сервер вернул некорректный идентификатор заявки. "
                    "Не запускайте регистрацию повторно."
                ) from None

            update_env_file({"STORE_REGISTRATION_REQUEST_ID": request_id})

        subprocess.run(
            [sys.executable, str(PROJECT_DIR / "run_email_worker.py")],
            cwd=PROJECT_DIR,
            check=True,
        )

        print("\nКод подтверждения отправлен. Проверьте почту.")
        code = input("Шестизначный код из письма: ").strip()

        if not re.fullmatch(r"\d{6}", code):
            raise ClientError("Код должен состоять из шести цифр.")

        data = request_json(
            base_url,
            "/stores/registration/confirm",
            {"email": email, "code": code},
            200,
        )

        credential_id, store_id, secret_key = validate_credential(data)

        try:
            vault = EncryptedStoreCredentialVault()
            vault.save(
                store_id=store_id,
                credential_id=credential_id,
                api_key=secret_key,
                base_url=base_url,
            )
        except (OSError, ValueError, sqlite3.Error):
            print(
                "\nМагазин создан, но сохранить ключ в защищённое хранилище не удалось."
            )
            print("Не запускайте регистрацию повторно.")
            print("Используйте восстановление API Key через email.")
            return 1

        try:
            update_env_file(
                {
                    "STORE_API_BASE_URL": base_url,
                    "STORE_REGISTRATION_REQUEST_ID": "",
                }
            )
        except ClientError:
            print("\nКлюч магазина сохранён в защищённом хранилище.")
            print("Не удалось обновить настройки .env.")
            return 1

        print("\nРегистрация завершена.")
        print("Ваш API Key (сохраните его в надёжном месте):")
        print(secret_key)
        print("Ключ также сохранён в зашифрованном хранилище.")
        return 0

    except (ClientError, KeyboardInterrupt, subprocess.CalledProcessError) as exc:
        print("\nОперация не завершена.")
        if not isinstance(exc, KeyboardInterrupt):
            print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
