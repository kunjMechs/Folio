import os

import pytest
from fastapi.testclient import TestClient

os.environ["FOLIO_USERS"] = "admin@gmail.com:Admin@1234, second@example.com:Other:pass1"

from app import api, store


@pytest.fixture
def client():
    with store.temporary_workspace(), TestClient(api.app) as c:
        c.post("/api/login", json=api.ADMIN).raise_for_status()
        yield c
