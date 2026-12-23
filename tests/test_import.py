from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api, store


@pytest.fixture
def client():
    with store.temporary_workspace(), TestClient(api.app) as c:
        yield c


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


def test_interrupted_sheet_recovers_without_duplicate_rows(client):
    import os
    import subprocess
    import sys

    upload(client)
    # A new process claims work and terminates without finishing its sheet.
    env = dict(os.environ, REVIEW_HOME=str(store.ROOT))
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app import store; import os; assert store.claim(); os._exit(7)",
        ],
        env=env,
    )
    assert result.returncode == 7
    from app import worker

    assert worker.step()
    with store.db() as d:
        assert (
            d.execute("select count(*) as n from records where sheet=2").fetchone()["n"]
            > 0
        )
        d.execute("update jobs set lease=0 where state='running'")
    assert worker.step()
    assert not worker.step()
    with store.db() as d:
        assert d.execute("select count(*) as n from parts").fetchone()["n"] == 8
        assert (
            d.execute("select attempt from jobs where sheet=1").fetchone()["attempt"]
            == 2
        )


def test_reject_over_page_limit(client):
    import pymupdf as fitz

    with fitz.open() as doc:
        for i in range(51):
            doc.new_page()
        data = doc.tobytes()
    assert (
        client.post(
            "/api/projects/test/revisions", files={"files": ("too-many.pdf", data)}
        ).status_code
        == 422
    )
    assert client.get("/api/projects/test").json()["sheets"] == []
