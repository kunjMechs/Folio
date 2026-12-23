from concurrent.futures import ThreadPoolExecutor

from test_import import client as client
from test_import import upload

from app import store


def test_postgres_queue_and_isolation(client):
    assert client.get("/api/health").json()["database"] == "postgresql"
    with store.db() as db:
        row = db.execute(
            "select current_schema() as workspace, version() as server"
        ).fetchone()
        assert row["server"].startswith("PostgreSQL") and row["workspace"].startswith(
            "folio_test_"
        )
        assert db.execute("select count(*) as n from revisions").fetchone()["n"] == 0
    upload(client)
    with ThreadPoolExecutor(4) as pool:
        jobs = list(pool.map(lambda _: store.claim(), range(4)))
    assert sorted(j["sheet"] for j in jobs if j) == [1, 2]


def test_locked_job_does_not_block_next_sheet(client):
    upload(client)
    with store.db() as db:
        db.execute("select id from jobs where sheet=1 for update")
        assert store.claim()["sheet"] == 2
    assert store.claim()["sheet"] == 1


def test_queryable_quantity_and_ambiguous_scan(client):
    from app import worker

    upload(client)
    assert worker.step()
    with store.db() as db:
        screw = db.execute("select record,qty from parts where item='2'").fetchone()
        assert screw["qty"] == 4
        row = next(r for r in store.records(db, 1) if r["id"] == screw["record"])
    r = client.patch(
        "/api/records/" + str(row["id"]),
        json=dict(
            fields=row["fields"] | {"qty": "A/R"},
            reviewer="QA",
            reason="Source specifies as required",
            version=0,
        ),
    )
    assert r.status_code == 200
    with store.db() as db:
        assert (
            db.execute("select qty from parts where item='2'").fetchone()["qty"] is None
        )
        assert (
            db.execute(
                "select fields->>'qty' as qty from records where id=%s", (row["id"],)
            ).fetchone()["qty"]
            == "A/R"
        )
