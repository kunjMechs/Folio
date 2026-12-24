from test_import import upload

from app import worker
from app.compare import visual


def test_visual():
    a, b = [
        {"path": "samples/Fixture-" + k + ".pdf", "page": i} for i, k in enumerate("AB")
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
    edit = {
        "version": 0,
        "fields": {"sheet": "4"},
        "reviewer": "Engineer",
        "reason": "Check",
    }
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
            {"path": "samples/Scan-A.png", "page": 0},
            {"path": "samples/Shifted.png", "page": 0},
            [],
        )["regions"]
        == []
    )


def test_parent_scope_and_relink(client):
    from app.compare import semantic

    def row(n):
        return {
            "id": 1,
            "kind": "bom",
            "fields": {"item": n, "name": "Bolt", "qty": "1", "material": "Steel"},
            "box": [0, 0, 1, 1],
        }

    assert len(semantic([row("1.1")], [row("2.1")])) == 2
    upload(client)
    worker.step()
    records = client.get("/api/projects/test").json()["sheets"][0]["records"]
    child = next(r for r in records if r["fields"].get("item") == "3.1")
    parent = next(r for r in records if r["fields"].get("item") == "2")
    r = client.patch(
        "/api/records/" + str(child["id"]),
        json={
            "fields": child["fields"] | {"item": "2.1"},
            "reviewer": "Test",
            "reason": "Change parent",
            "version": 0,
        },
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
    from app.compare import semantic
    from app.extract import extract

    sets = [
        [
            row | {"id": i}
            for i, row in enumerate(extract("samples/" + name + ".png", 0))
        ]
        for name in ["Scan-A", "Shifted"]
    ]
    assert semantic(*sets) == []


def test_same_files_with_updated_ocr_boxes_get_new_visual_comparison(
    client, monkeypatch
):
    from app import compare, store

    calls = []

    def record_masks(a, b, ignore):
        calls.append(ignore)
        return {"regions": [], "aligned": True}

    monkeypatch.setattr(compare, "visual", record_masks)
    for i in range(2):
        assert upload(client).status_code == 202
        assert upload(client, "Fixture-B.pdf").status_code == 202
        for j in range(4):
            rows = []
            if i and j == 0:
                rows.append(
                    {
                        "box": [0.3, 0.4, 0.6, 0.7],
                        "kind": "callout",
                        "method": "OCR",
                        "fields": {"text": "7.50"},
                    }
                )
            store.finish(store.claim(), rows)
        for _ in range(2):
            assert (
                client.get(
                    f"/api/compare/{1 + 4 * i}/{4 + 4 * i}?confirmed=true"
                ).status_code
                == 200
            )
    assert calls == [[], [[0.3, 0.4, 0.6, 0.7]]]
