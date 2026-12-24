import pytest
from fastapi.testclient import TestClient

from app import api, store


@pytest.fixture
def client():
    with store.temporary_workspace(), TestClient(api.app) as c:
        c.post("/api/login", json=api.ADMIN).raise_for_status()
        yield c
