import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from app import api, store, worker


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    store.init()
    return TestClient(api.app)


def upload(c, name="Fixture-A.pdf"):
    return c.post(
        "/api/projects/test/revisions",
        files=[("files", (name, Path("samples", name).read_bytes()))],
    )


def test_upload(client):
    assert (
        client.post(
            "/api/projects/test/revisions", files={"files": ("x.pdf", b"bad")}
        ).status_code
        == 422
    )
    assert upload(client).status_code == 202
    first = store.claim()
    with store.db() as d:
        d.execute("update jobs set lease=0")
    second = store.claim()
    assert first["id"] == second["id"]
    assert not store.finish(first, [])
    assert store.finish(second, [])
    assert len(client.get("/api/projects/test").json()["sheets"]) == 2
