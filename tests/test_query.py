"""Parts are queryable by assembly with their source location, and a project can be removed whole."""

from pathlib import Path

from test_import import upload

from app import store, worker


def process(client):
    assert upload(client).status_code == 202
    while worker.step():
        pass


def test_bom_query_by_assembly_and_text(client):
    process(client)
    rows = client.get("/api/projects/test/bom").json()
    assert rows and all(
        r["file"] == "Fixture-A.pdf"
        and r["page"] >= 1
        and store.valid_box(r["box"])
        and r["path"][-1] == r["item"]
        for r in rows
    )
    child = next(r for r in rows if r["depth"] == 1)
    parent = next(r for r in rows if r["record"] == child["parent"])
    assert child["path"] == [parent["item"], child["item"]]
    assert child["item"].startswith(parent["item"] + ".")

    under = client.get(f"/api/projects/test/bom?under={parent['record']}").json()
    assert [r["record"] for r in under] == [
        r["record"] for r in rows if r["parent"] == parent["record"]
    ]

    screws = client.get("/api/projects/test/bom?q=SCREW").json()
    assert screws and all("screw" in r["name"].lower() for r in screws)
    assert {r["qty"] for r in screws} == {4}
    # Search text is literal. A wildcard must not match every row.
    assert client.get("/api/projects/test/bom?q=%25").json() == []


def test_identical_items_under_different_parents_stay_distinct(client):
    upload(client)
    job = store.claim()
    rows = [
        {
            "kind": "bom",
            "fields": {"item": i, "name": n, "qty": "1", "material": "Steel"},
            "method": "Vector",
            "box": [0.1, 0.2, 0.4, 0.5],
        }
        for i, n in [("1", "Frame"), ("1.1", "Pin"), ("2", "Cover"), ("2.1", "Pin")]
    ]
    assert store.finish(job, rows)
    pins = client.get("/api/projects/test/bom?q=pin").json()
    assert [p["path"] for p in pins] == [["1", "1.1"], ["2", "2.1"]]
    assert len({p["parent"] for p in pins}) == 2


def test_delete_project_removes_records_jobs_and_files(client):
    process(client)
    with store.db() as d:
        relative = d.execute("select path from files").fetchone()["path"]
    # Stored paths are relative, so a moved upload directory still resolves.
    assert not Path(relative).is_absolute()
    folder = store.ROOT / Path(relative).parts[0]
    assert folder.is_dir()
    assert client.delete("/api/projects/test").status_code == 204
    assert not folder.exists()
    with store.db() as d:
        for table in (
            "projects",
            "revisions",
            "files",
            "sheets",
            "jobs",
            "attempts",
            "records",
            "parts",
            "callouts",
            "history",
        ):
            assert not d.execute(f"select 1 from {table}").fetchone(), table
    assert client.get("/api/projects").json() == []
    assert client.delete("/api/projects/test").status_code == 404


def test_parts_list_continued_on_next_sheet_keeps_its_assembly(client):
    upload(client)

    def rows(*items):
        return [
            {
                "kind": "bom",
                "fields": {
                    "item": i,
                    "name": "Part " + i,
                    "qty": "1",
                    "material": "Steel",
                },
                "method": "Vector",
                "box": [0.1, 0.2, 0.4, 0.5],
            }
            for i in items
        ]

    # The continuation sheet finishes first. Its child must still find the parent later.
    first, second = store.claim(), store.claim()
    assert store.finish(second, rows("5.1", "6.1"))
    assert store.finish(first, rows("5", "6", "6"))
    found = {
        r["item"]: r
        for r in client.get("/api/projects/test/bom").json()
        if "." in r["item"]
    }
    assert found["5.1"]["path"] == ["5", "5.1"]
    assert (
        found["5.1"]["sheet"]
        != client.get("/api/projects/test/bom?q=5").json()[0]["sheet"]
    )
    # Two candidates for item 6 leave 6.1 unlinked and flagged for review.
    assert found["6.1"]["parent"] is None


def test_database_rejects_bad_evidence_and_assembly_loops(client):
    import psycopg
    import pytest
    from psycopg.types.json import Jsonb

    process(client)
    upload(client, "Fixture-B.pdf")
    with store.db() as d:
        part = d.execute(
            "select r.id,r.sheet,r.parent from records r join parts p on p.record=r.id where p.item='3.1' order by r.id limit 1"
        ).fetchone()
        other = d.execute(
            "select id from sheets where revision<>(select revision from sheets where id=%s) limit 1",
            (part["sheet"],),
        ).fetchone()["id"]

    who = {"reviewer": "Engineer", "reason": "Check"}

    def refused(statement, values):
        with pytest.raises(psycopg.errors.CheckViolation), store.db() as d:
            d.execute(statement, values)

    # Outside the sheet, inverted, and wrong length.
    for box in ([0.2, 0.2, 1.2, 0.4], [0.5, 0.2, 0.4, 0.4], [0.1, 0.2, 0.3]):
        refused("update records set box=%s where id=%s", (Jsonb(box), part["id"]))
    refused("update records set kind='other' where id=%s", (part["id"],))
    # A region of another revision cannot be evidence for this record.
    refused(
        "insert into anchors(record,sheet,box) values(%s,%s,%s)",
        (part["id"], other, Jsonb([0.1, 0.1, 0.2, 0.2])),
    )
    assert (
        client.post(
            f"/api/records/{part['id']}/anchors",
            json={"sheet": other, "box": [0.1, 0.1, 0.2, 0.2]} | who,
        ).status_code
        == 422
    )
    # A parent may not hang below its own child.
    refused("update records set parent=%s where id=%s", (part["id"], part["parent"]))
    ok = client.post(
        f"/api/records/{part['id']}/anchors",
        json={"sheet": part["sheet"], "box": [0.1, 0.1, 0.2, 0.2]} | who,
    )
    assert ok.status_code == 201
    row = next(
        r
        for s in client.get("/api/projects/test").json()["sheets"]
        for r in s["records"]
        if r["id"] == part["id"]
    )
    assert row["anchors"] == [{"sheet": part["sheet"], "box": [0.1, 0.1, 0.2, 0.2]}]


def test_tolerances_are_queryable_with_limits_and_source(client):
    process(client)
    bore = client.get("/api/projects/test/callouts?type=tolerance").json()[0]
    assert (bore["text"], bore["symbol"]) == ("Ø12 ±0.10", "Ø")
    assert (bore["nominal"], bore["upper"], bore["lower"]) == (12, 0.1, -0.1)
    assert bore["file"] == "Fixture-A.pdf" and bore["page"] == 1
    assert store.valid_box(bore["box"])
    kinds = {c["type"] for c in client.get("/api/projects/test/callouts").json()}
    # The circled item number is a balloon, never a dimension.
    assert {"tolerance", "dimension", "balloon"} <= kinds
    saved = client.patch(
        f"/api/records/{bore['record']}",
        json={
            "fields": {"text": "Ø12 +0.05 -0.02"},
            "reviewer": "QA",
            "reason": "Asymmetric limits on the print",
            "version": 0,
        },
    )
    assert saved.status_code == 200
    (bore,) = client.get("/api/projects/test/callouts?q=%2B0.05").json()
    assert (bore["upper"], bore["lower"], bore["edited"]) == (0.05, -0.02, True)
    # The audit entry keeps the region the reviewer was looking at.
    assert client.get("/api/projects/test").json()["history"][0]["box"] == bore["box"]


def test_two_parts_lists_on_one_sheet_keep_their_own_parents():
    from app import store

    def row(item, table):
        extra = {"table": table} if table else {}
        fields = {
            "item": item,
            "name": f"part {item}",
            "qty": "2 EA",
            "material": "Steel",
        }
        return {
            "kind": "bom",
            "box": [0.1, 0.1, 0.2, 0.2],
            "fields": fields,
            "method": "PDF text",
            "flag": 0,
            "extra": extra,
        }

    with store.temporary_workspace(), store.db() as d:
        d.execute("insert into projects(name) values('p')")
        v = d.execute(
            "insert into revisions(project,name,label) values('p','a','A') returning id"
        ).fetchone()["id"]
        f = d.execute(
            "insert into files(revision,name,path,digest,bytes) values(%s,'a','a/0.pdf',%s,1) returning id",
            (v, "0" * 64),
        ).fetchone()["id"]
        s = d.execute(
            "insert into sheets(revision,file,page,w,h) values(%s,%s,0,1,1) returning id",
            (v, f),
        ).fetchone()["id"]
        ids = [
            store.add(d, s, row(i, t))
            for i, t in (("1", 0), ("1.1", 0), ("1", 2), ("1.1", 2))
        ]
        store.relink(d, s)
        got = {r["id"]: r for r in d.execute("select id,parent from records")}
        assert got[ids[1]]["parent"] == ids[0] and got[ids[3]]["parent"] == ids[2]
        assert [r["qty"] for r in d.execute("select qty from parts")] == [2, 2, 2, 2]
