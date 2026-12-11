import sqlite3
from contextlib import closing

import pytest
from fastapi import FastAPI, Request

from api.dependencies import (
    get_purchase_database_path,
)


def create_request() -> Request:
    app = FastAPI()
    return Request({"type": "http", "app": app})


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


def test_register_store_factory_creates_stores_table(
    tmp_path,
    monkeypatch,
):
    from api.dependencies import get_register_store_use_case
    from application.register_store_use_case import RegisterStoreUseCase

    database_path = tmp_path / "purchases.db"

    monkeypatch.setenv(
        "PURCHASES_DATABASE_PATH",
        str(database_path),
    )

    use_case = get_register_store_use_case(create_request())

    assert isinstance(use_case, RegisterStoreUseCase)

    with closing(sqlite3.connect(database_path)) as connection, connection:
        table = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'stores'
            """).fetchone()

    assert table is not None


def test_admin_api_key_accepts_valid_key(monkeypatch):
    from api.dependencies import get_admin_api_key

    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    get_admin_api_key("test-admin-secret")


def test_admin_api_key_rejects_invalid_key(monkeypatch):
    from fastapi import HTTPException

    from api.dependencies import get_admin_api_key

    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-secret")

    with pytest.raises(HTTPException) as error:
        get_admin_api_key("wrong-secret")

    assert error.value.status_code == 401


def test_admin_api_key_rejects_when_not_configured(monkeypatch):
    from fastapi import HTTPException

    from api.dependencies import get_admin_api_key

    monkeypatch.delenv("ADMIN_API_KEY", raising=False)

    with pytest.raises(HTTPException) as error:
        get_admin_api_key("test-admin-secret")

    assert error.value.status_code == 401


def test_authenticated_store_id_rejects_invalid_api_key(tmp_path):
    from fastapi import HTTPException

    from api.dependencies import get_authenticated_store_id
    from application.authenticate_store_use_case import (
        AuthenticateStoreUseCase,
    )
    from infrastructure.sqlite_store_credential_repository import (
        SQLiteStoreCredentialRepository,
    )
    from infrastructure.sqlite_store_repository import SQLiteStoreRepository

    database_path = tmp_path / "authentication.db"
    store_repository = SQLiteStoreRepository(database_path)
    credential_repository = SQLiteStoreCredentialRepository(database_path)
    use_case = AuthenticateStoreUseCase(
        store_repository,
        credential_repository,
    )

    with pytest.raises(HTTPException) as error:
        get_authenticated_store_id(
            api_key="invalid-key",
            use_case=use_case,
        )

    assert error.value.status_code == 401
    assert error.value.detail == "Invalid or inactive API key"
