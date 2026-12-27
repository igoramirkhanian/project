from types import SimpleNamespace
from typing import TypedDict
from uuid import UUID

import delete_store


class UseCaseCalls(TypedDict):
    get: list[str]
    create: list[tuple[str, UUID]]
    confirm: list[tuple[UUID, str]]


OPERATION_ID = UUID("87654321-4321-8765-4321-876543218765")


def prepare_database(tmp_path, monkeypatch):
    database_path = tmp_path / "purchases.db"
    database_path.touch()

    monkeypatch.setattr(
        delete_store,
        "get_purchase_database_path",
        lambda: database_path,
    )

    return database_path


def install_use_cases(
    monkeypatch,
    *,
    existing_request=None,
    created_request=None,
    confirmed=True,
):
    calls: UseCaseCalls = {
        "get": [],
        "create": [],
        "confirm": [],
    }

    class FakeGetRequestUseCase:
        def execute(self, email):
            calls["get"].append(email)
            return existing_request

    class FakeCreateRequestUseCase:
        def execute(self, email, operation_id):
            calls["create"].append((email, operation_id))
            return created_request

    class FakeConfirmRequestUseCase:
        def execute(self, operation_id, code):
            calls["confirm"].append((operation_id, code))
            return confirmed

    monkeypatch.setattr(
        delete_store,
        "create_store_deletion_use_cases",
        lambda: (
            FakeCreateRequestUseCase(),
            FakeGetRequestUseCase(),
            FakeConfirmRequestUseCase(),
        ),
    )

    return calls


def install_successful_worker(monkeypatch):
    calls = []

    def run_worker(*args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(
        delete_store.subprocess,
        "run",
        run_worker,
    )

    return calls


def install_answers(monkeypatch, *answers):
    values = iter(answers)

    monkeypatch.setattr(
        "builtins.input",
        lambda _prompt: next(values),
    )


def test_main_stops_when_database_is_missing(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.setattr(
        delete_store,
        "get_purchase_database_path",
        lambda: tmp_path / "missing.db",
    )

    assert delete_store.main() == 1
    assert "Основная база данных не найдена." in capsys.readouterr().out


def test_main_rejects_empty_email(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)
    install_answers(monkeypatch, "   ")

    assert delete_store.main() == 1
    assert "Email" in capsys.readouterr().out


def test_main_does_not_reveal_missing_store(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)
    calls = install_use_cases(monkeypatch)

    install_answers(monkeypatch, "missing@example.com")

    assert delete_store.main() == 1

    output = capsys.readouterr().out
    assert "Магазин не найден или не может быть удалён." in output
    assert calls["get"] == ["missing@example.com"]
    assert len(calls["create"]) == 1
    assert calls["create"][0][0] == "missing@example.com"


def test_main_normalizes_email(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)
    calls = install_use_cases(monkeypatch)

    install_answers(monkeypatch, "  SHOP@EXAMPLE.COM  ")

    assert delete_store.main() == 1
    assert calls["get"] == ["shop@example.com"]
    assert len(calls["create"]) == 1
    assert calls["create"][0][0] == "shop@example.com"


def test_main_reuses_existing_pending_operation(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="pending",
    )

    calls = install_use_cases(
        monkeypatch,
        existing_request=request,
    )

    worker_calls = install_successful_worker(monkeypatch)

    install_answers(
        monkeypatch,
        "shop@example.com",
        "123456",
    )

    assert delete_store.main() == 0
    assert calls["create"] == []
    assert calls["confirm"] == [
        (OPERATION_ID, "123456"),
    ]
    assert worker_calls


def test_main_creates_new_operation_when_request_is_absent(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    created_request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="pending",
    )

    calls = install_use_cases(
        monkeypatch,
        created_request=created_request,
    )

    worker_calls = install_successful_worker(monkeypatch)

    monkeypatch.setattr(
        delete_store.uuid,
        "uuid4",
        lambda: OPERATION_ID,
    )

    install_answers(
        monkeypatch,
        "shop@example.com",
        "123456",
    )

    assert delete_store.main() == 0
    assert calls["create"] == [
        ("shop@example.com", OPERATION_ID),
    ]
    assert calls["confirm"] == [
        (OPERATION_ID, "123456"),
    ]
    assert worker_calls


def test_main_does_not_claim_email_was_sent_when_worker_fails(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    created_request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="pending",
    )

    install_use_cases(
        monkeypatch,
        created_request=created_request,
    )

    calls = []

    def fail_worker(*args, **kwargs):
        calls.append((args, kwargs))
        raise delete_store.subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(
        delete_store.subprocess,
        "run",
        fail_worker,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 1

    output = capsys.readouterr().out.lower()
    assert "код отправлен" not in output
    assert calls


def test_main_confirms_with_entered_code(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    created_request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="pending",
    )

    calls = install_use_cases(
        monkeypatch,
        created_request=created_request,
    )

    install_successful_worker(monkeypatch)

    install_answers(
        monkeypatch,
        "shop@example.com",
        "123456",
    )

    assert delete_store.main() == 0
    assert calls["confirm"] == [
        (OPERATION_ID, "123456"),
    ]
    assert "Магазин успешно удалён." in capsys.readouterr().out


def test_main_passes_invalid_code_to_use_case(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    created_request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="pending",
    )

    calls = install_use_cases(
        monkeypatch,
        created_request=created_request,
        confirmed=False,
    )

    install_successful_worker(monkeypatch)

    install_answers(
        monkeypatch,
        "shop@example.com",
        "wrong",
    )

    assert delete_store.main() == 1
    assert calls["confirm"] == [
        (OPERATION_ID, "wrong"),
    ]


def test_main_stops_when_existing_request_is_completed(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="completed",
    )

    calls = install_use_cases(
        monkeypatch,
        existing_request=request,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 0
    assert calls["confirm"] == []
    assert "Магазин уже удалён." in capsys.readouterr().out


def test_main_rejects_expired_existing_request(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="expired",
    )

    install_use_cases(
        monkeypatch,
        existing_request=request,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 1
    assert "Предыдущую операцию нельзя продолжить." in capsys.readouterr().out


def test_main_rejects_locked_existing_request(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="locked",
    )

    install_use_cases(
        monkeypatch,
        existing_request=request,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 1
    assert "Предыдущую операцию нельзя продолжить." in capsys.readouterr().out


def test_main_handles_eof_during_email_input(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    def raise_eof(_prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", raise_eof)

    assert delete_store.main() == 1

    output = capsys.readouterr().out
    assert "Операция удаления не завершена." in output


def test_main_handles_runtime_error_from_database_path(
    monkeypatch,
    capsys,
):
    def raise_runtime_error():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(
        delete_store,
        "get_purchase_database_path",
        raise_runtime_error,
    )

    assert delete_store.main() == 1

    output = capsys.readouterr().out
    assert "database unavailable" in output
    assert "Операция удаления не завершена." in output


def test_main_stops_when_new_request_is_already_completed(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="completed",
    )

    install_use_cases(
        monkeypatch,
        created_request=request,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 0
    assert "Магазин уже удалён." in capsys.readouterr().out


def test_main_rejects_new_request_with_expired_status(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="expired",
    )

    install_use_cases(
        monkeypatch,
        created_request=request,
    )

    install_answers(monkeypatch, "shop@example.com")

    assert delete_store.main() == 1
    assert "Не удалось создать запрос на удаление." in capsys.readouterr().out


def test_main_does_not_run_worker_for_confirmed_request(
    tmp_path,
    monkeypatch,
    capsys,
):
    prepare_database(tmp_path, monkeypatch)

    request = SimpleNamespace(
        operation_id=OPERATION_ID,
        email="shop@example.com",
        status="confirmed",
    )

    calls = install_use_cases(
        monkeypatch,
        existing_request=request,
    )

    worker_calls = []

    def unexpected_worker(*args, **kwargs):
        worker_calls.append((args, kwargs))
        raise AssertionError("Worker must not run for confirmed request")

    monkeypatch.setattr(
        delete_store.subprocess,
        "run",
        unexpected_worker,
    )

    install_answers(
        monkeypatch,
        "shop@example.com",
        "123456",
    )

    assert delete_store.main() == 0
    assert worker_calls == []
    assert calls["confirm"] == [
        (OPERATION_ID, "123456"),
    ]
    assert "Магазин успешно удалён." in capsys.readouterr().out
