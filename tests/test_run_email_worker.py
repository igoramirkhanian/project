from unittest.mock import Mock

import run_email_worker


def test_main_loads_environment_before_creating_use_case(monkeypatch):
    calls = []

    class FakeUseCase:
        def execute(self):
            calls.append("execute")
            return 3

    def fake_load_dotenv():
        calls.append("load_dotenv")

    def fake_create_use_case():
        calls.append("create_use_case")
        return FakeUseCase()

    monkeypatch.setattr(run_email_worker, "load_dotenv", fake_load_dotenv)
    monkeypatch.setattr(
        run_email_worker,
        "create_send_pending_emails_use_case",
        fake_create_use_case,
    )

    result = run_email_worker.main()

    assert result == 0
    assert calls == ["load_dotenv", "create_use_case", "execute"]


def test_main_prints_processed_count(monkeypatch, capsys):
    use_case = Mock()
    use_case.execute.return_value = 7

    monkeypatch.setattr(run_email_worker, "load_dotenv", Mock())
    monkeypatch.setattr(
        run_email_worker,
        "create_send_pending_emails_use_case",
        lambda: use_case,
    )

    result = run_email_worker.main()

    assert result == 0
    assert capsys.readouterr().out == ("Email worker processed 7 message(s).\n")


def test_main_returns_error_when_configuration_is_invalid(
    monkeypatch,
):
    monkeypatch.setattr(run_email_worker, "load_dotenv", Mock())

    def fail_creation():
        raise RuntimeError("SMTP configuration is invalid")

    monkeypatch.setattr(
        run_email_worker,
        "create_send_pending_emails_use_case",
        fail_creation,
    )

    assert run_email_worker.main() == 1


def test_main_returns_error_when_execution_fails(monkeypatch):
    use_case = Mock()
    use_case.execute.side_effect = OSError("Database unavailable")

    monkeypatch.setattr(run_email_worker, "load_dotenv", Mock())
    monkeypatch.setattr(
        run_email_worker,
        "create_send_pending_emails_use_case",
        lambda: use_case,
    )

    assert run_email_worker.main() == 1


def test_script_entrypoint_exits_with_main_result(monkeypatch):
    import runpy

    import dotenv
    import pytest

    import bootstrap_email_worker

    class FakeUseCase:
        def execute(self):
            return 2

    monkeypatch.setattr(dotenv, "load_dotenv", Mock())
    monkeypatch.setattr(
        bootstrap_email_worker,
        "create_send_pending_emails_use_case",
        lambda: FakeUseCase(),
    )

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path("run_email_worker.py", run_name="__main__")

    assert exc_info.value.code == 0
