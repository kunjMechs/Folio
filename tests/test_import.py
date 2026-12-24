from pathlib import Path

from app import store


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
        check=False,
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
    assert client.get("/api/projects/test").status_code == 404


def test_full_package_retries_one_failed_sheet_and_retains_its_neighbours(
    client, monkeypatch
):
    import pymupdf as fitz

    from app import worker

    with fitz.open() as doc:
        for i in range(50):
            p = doc.new_page()
            p.insert_text((40, 80), f"Part number: AB-{i:02}")
            p.insert_text((40, 110), f"Sheet: {i + 1}")
        data = doc.tobytes()
    response = client.post(
        "/api/projects/Batch/revisions", files={"files": ("Set.pdf", data)}
    )
    assert response.status_code == 202
    with monkeypatch.context() as fault:

        def fail(*args, **kwargs):
            raise TimeoutError("Controlled extraction timeout")

        fault.setattr(worker.subprocess, "run", fail)
        fault.setattr(store, "RETRY_SECONDS", 0)
        # The sheet is retried on its own until the attempt budget is spent.
        for expected in ("queued", "queued", "failed"):
            assert worker.step()
            assert (
                client.get("/api/projects/Batch").json()["sheets"][0]["state"]
                == expected
            )
    assert [a["outcome"] for a in client.get("/api/sheets/1/attempts").json()] == [
        "retry",
        "retry",
        "failed",
    ]
    assert worker.step()
    partial = client.get("/api/export/Batch/json").json()
    assert partial["status"] == "Incomplete"
    assert [s["state"] for s in partial["sheets"][:3]] == ["failed", "done", "queued"]
    ids = [r["id"] for r in partial["sheets"][1]["records"]]
    assert client.post("/api/retry/1").status_code == 200
    assert client.post("/api/retry/2").status_code == 404
    for _ in range(49):
        assert worker.step()
    assert not worker.step()
    assert client.get("/api/sheets/1/attempts").json()[-1]["outcome"] == "done"
    result = client.get("/api/export/Batch/json").json()
    assert result["status"] == "Unverified"
    assert len(result["sheets"]) == 50
    assert [r["id"] for r in result["sheets"][1]["records"]] == ids
    for i, s in enumerate(result["sheets"]):
        assert s["page"] == i and s["state"] == "done" and s["source_name"] == "Set.pdf"
        assert [r["fields"] for r in s["records"]] == [
            {"part": f"AB-{i:02}"},
            {"sheet": str(i + 1)},
        ]
        assert all(
            r["sheet"] == s["id"] and store.valid_box(r["box"]) for r in s["records"]
        )


def test_failed_attempt_waits_before_its_retry(client, monkeypatch):
    from app import worker

    upload(client)
    monkeypatch.setattr(store, "RETRY_SECONDS", 60)
    with monkeypatch.context() as fault:
        fault.setattr(
            worker.subprocess,
            "run",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("slow")),
        )
        assert worker.step()
    first, second = client.get("/api/projects/test").json()["sheets"]
    assert first["state"] == "queued" and 55 < first["retry_in"] <= 75
    assert first["error"] == "slow" and first["attempt"] == 1
    # The waiting sheet does not hold up its neighbour, and is not taken early.
    assert store.claim()["sheet"] == second["id"]
    assert store.claim() is None


def test_launch_resumes_work_left_running(client):
    upload(client)
    left = store.claim()
    assert store.recover() == 1
    again = store.claim()
    assert again["sheet"] == left["sheet"] and again["attempt"] == 2
    # The earlier holder of the lease can no longer write.
    assert not store.finish(left, [])
    assert store.finish(again, [])
    assert [a["outcome"] for a in client.get("/api/sheets/1/attempts").json()] == [
        "lost",
        "done",
    ]
