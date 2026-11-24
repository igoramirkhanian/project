from fastapi import FastAPI, Request

from api.repository_provider import get_repository_provider


def create_request(app: FastAPI) -> Request:
    return Request(
        {
            "type": "http",
            "app": app,
        }
    )


def test_provider_reuses_repositories_for_same_database(tmp_path):
    app = FastAPI()
    database_path = tmp_path / "purchases.db"
    request = create_request(app)

    first = get_repository_provider(request, database_path)
    second = get_repository_provider(request, database_path)

    assert first is second
    assert first.purchase_repository is second.purchase_repository
    assert first.store_repository is second.store_repository
    assert first.store_credential_repository is second.store_credential_repository


def test_provider_recreates_repositories_for_different_database(
    tmp_path,
):
    app = FastAPI()
    request = create_request(app)

    first = get_repository_provider(
        request,
        tmp_path / "first.db",
    )
    second = get_repository_provider(
        request,
        tmp_path / "second.db",
    )

    assert first is not second
    assert first.database_path != second.database_path


def test_providers_are_isolated_between_applications(tmp_path):
    first_app = FastAPI()
    second_app = FastAPI()
    database_path = tmp_path / "purchases.db"

    first = get_repository_provider(
        create_request(first_app),
        database_path,
    )
    second = get_repository_provider(
        create_request(second_app),
        database_path,
    )

    assert first is not second
    assert first.purchase_repository is not second.purchase_repository
