import sqlite3

from api.dependencies import (
    get_add_purchases_use_case,
    get_purchase_database_path,
)


def test_database_path_uses_environment_variable(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "custom.db"

    monkeypatch.setenv(
        "PURCHASES_DATABASE_PATH",
        str(database_path),
    )

    assert get_purchase_database_path() == database_path


def test_factory_creates_use_case_with_sqlite_repository(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "purchases.db"

    monkeypatch.setenv(
        "PURCHASES_DATABASE_PATH",
        str(database_path),
    )

    get_add_purchases_use_case()

    with sqlite3.connect(database_path) as connection:
        table = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'purchases'
            """).fetchone()

    assert table is not None


def test_database_path_uses_default_when_environment_variable_is_missing(
    monkeypatch,
):
    from api import dependencies

    monkeypatch.delenv(
        "PURCHASES_DATABASE_PATH",
        raising=False,
    )

    expected_path = (
        dependencies.Path(dependencies.__file__).resolve().parent.parent
        / "purchases.db"
    )

    assert get_purchase_database_path() == expected_path
