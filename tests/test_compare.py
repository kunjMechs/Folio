from test_import import upload, client as client
from app import worker

from app.compare import visual


def test_visual():
    a, b = [
        dict(path="samples/Fixture-" + k + ".pdf", page=i) for i, k in enumerate("AB")
    ]
    assert sorted(r["type"] for r in visual(a, b, [])["regions"]) == [
        "Added",
        "Added",
        "Moved",
        "Removed",
    ]


def test_edit(client):
    upload(client)
    assert worker.step()
    row = client.get("/api/projects/test").json()["sheets"][0]["records"][0]
    url = "/api/records/" + str(row["id"])
    edit = dict(version=0, fields={"sheet": "4"}, reviewer="Engineer", reason="Check")
    assert client.patch(url, json=edit).status_code == 200
    assert client.patch(url, json=edit).status_code == 409
    assert len(client.get("/api/projects/test").json()["history"]) == 1


def test_crop_and_history(client):
    upload(client)
    assert worker.step()
    r = client.get("/api/projects/test").json()["sheets"][0]["records"][0]
    assert client.get("/api/crop/" + str(r["id"])).content.startswith(b"\x89PNG")


def test_shift():
    assert (
        visual(
            dict(path="samples/Scan-A.png", page=0),
            dict(path="samples/Shifted.png", page=0),
            [],
        )["regions"]
        == []
    )


def test_parent_scope_and_relink(client):
    from app.compare import semantic

    def row(n):
        return dict(
            id=1,
            kind="bom",
            fields=dict(item=n, name="Bolt", qty="1", material="Steel"),
            box=[0, 0, 1, 1],
        )

    assert len(semantic([row("1.1")], [row("2.1")])) == 2
    upload(client)
    worker.step()
    records = client.get("/api/projects/test").json()["sheets"][0]["records"]
    child = next(r for r in records if r["fields"].get("item") == "3.1")
    parent = next(r for r in records if r["fields"].get("item") == "2")
    r = client.patch(
        "/api/records/" + str(child["id"]),
        json=dict(
            fields=child["fields"] | {"item": "2.1"},
            reviewer="Test",
            reason="Change parent",
            version=0,
        ),
    )
    assert r.status_code == 200
    rows = client.get("/api/projects/test").json()["sheets"][0]["records"]
    assert next(r for r in rows if r["id"] == child["id"])["parent"] == parent["id"]


def test_pair_gate(client):
    upload(client)
    upload(client, "Fixture-B.pdf")
    for i in range(4):
        worker.step()
    assert client.get("/api/compare/1/3").status_code == 409
    assert client.get("/api/export/test/html?a=1&b=3").status_code == 409
    assert client.get("/api/compare/1/3?confirmed=true").status_code == 200
    assert client.get("/api/compare/1/4").status_code == 200


def test_shifted_records():
    from app.extract import extract
    from app.compare import semantic

    sets = [
        [
            row | dict(id=i)
            for i, row in enumerate(extract("samples/" + name + ".png", 0))
        ]
        for name in ["Scan-A", "Shifted"]
    ]
    assert semantic(*sets) == []
