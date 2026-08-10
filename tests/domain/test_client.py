from uuid import UUID

from domain.client import Client


def test_create_client_generates_uuid():
    client = Client.create()

    assert isinstance(client.id, UUID)
