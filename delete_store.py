import subprocess
import sys
import uuid
from pathlib import Path

from api.dependencies import get_purchase_database_path
from bootstrap_store_deletion import create_store_deletion_use_cases
from domain.store_deletion_status import StoreDeletionStatus

PROJECT_DIR = Path(__file__).resolve().parent


def main() -> int:
    try:
        database_path = get_purchase_database_path()

        if not database_path.is_file():
            print("Основная база данных не найдена.")
            return 1

        email = input("Введите email магазина: ").strip().lower()

        if not email:
            print("Email не может быть пустым.")
            return 1

        (
            create_request_use_case,
            get_request_use_case,
            confirm_request_use_case,
        ) = create_store_deletion_use_cases()

        request = get_request_use_case.execute(email)

        if request is not None:
            status = StoreDeletionStatus(request.status)

            if status == StoreDeletionStatus.COMPLETED:
                print("Магазин уже удалён.")
                return 0

            if status not in {
                StoreDeletionStatus.PENDING,
                StoreDeletionStatus.CONFIRMED,
            }:
                print("Предыдущую операцию нельзя продолжить.")
                return 1

        else:
            operation_id = uuid.uuid4()

            request = create_request_use_case.execute(
                email,
                operation_id,
            )

            if request is None:
                print("Магазин не найден или не может быть удалён.")
                return 1

            status = StoreDeletionStatus(request.status)

            if status == StoreDeletionStatus.COMPLETED:
                print("Магазин уже удалён.")
                return 0

            if status not in {
                StoreDeletionStatus.PENDING,
                StoreDeletionStatus.CONFIRMED,
            }:
                print("Не удалось создать запрос на удаление.")
                return 1

        if status == StoreDeletionStatus.PENDING:
            subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_DIR / "run_email_worker.py"),
                ],
                cwd=PROJECT_DIR,
                check=True,
            )

            print(
                "Проверьте почту: код подтверждения отправлен, если письмо обработано worker."
            )

        code = input("Введите шестизначный код подтверждения: ").strip()

        completed = confirm_request_use_case.execute(
            request.operation_id,
            code,
        )

        if not completed:
            print("Подтверждение не принято. Удаление не завершено.")
            return 1

        print("Магазин успешно удалён.")
        return 0

    except subprocess.CalledProcessError:
        print("\nНе удалось обработать очередь электронной почты.")
        print("Запрос сохранён. Повторите операцию с тем же email.")
        return 1

    except (RuntimeError, ValueError, OSError, KeyboardInterrupt, EOFError) as error:
        print("\nОперация удаления не завершена.")

        if isinstance(error, (RuntimeError, ValueError, OSError)):
            print(str(error))

        print("Если запрос уже создан, повторите операцию с тем же email.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
