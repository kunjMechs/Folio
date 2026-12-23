from test_import import upload, client as client
from app import worker


def test_reports(client):
    upload(client)
    assert worker.step()
    for fmt in ["html", "csv", "json"]:
        r = client.get("/api/export/test/" + fmt + "?b=1")
        assert r.status_code == 200
        assert "Socket cap screw" in r.text
    assert "Incomplete" in client.get("/api/export/test/html?b=1").text


def test_step(client):
    with open("samples/Plate-B.step", "rb") as f:
        r = client.post("/api/model", files={"file": ("b.step", f)})
    if r.status_code == 503:
        import pytest

        pytest.skip("FreeCAD unavailable")
    assert r.json()["bounds"] == [120, 60, 10]


def test_source_names(client):
    from pathlib import Path

    files = [
        ("files", (name, Path("samples", name).read_bytes()))
        for name in ["Fixture-A.pdf", "Fixture-B.pdf"]
    ]
    assert client.post("/api/projects/multi/revisions", files=files).status_code == 202
    for _ in range(4):
        assert worker.step()
    sheets = client.get("/api/projects/multi").json()["sheets"]
    assert [s["source_name"] for s in sheets] == ["Fixture-A.pdf"] * 2 + [
        "Fixture-B.pdf"
    ] * 2
    for fmt in ["json", "csv", "html"]:
        assert "Fixture-B.pdf" in client.get("/api/export/multi/" + fmt).text


def test_correction_does_not_cross_revisions(client):
    upload(client)
    upload(client)
    for _ in range(4):
        assert worker.step()
    rows = client.get("/api/projects/test").json()["sheets"]

    def screw(page):
        return next(r for r in page["records"] if r["fields"].get("item") == "2")

    a = screw(rows[0])
    response = client.patch(
        "/api/records/" + str(a["id"]),
        json={
            "reviewer": "QA",
            "reason": "control",
            "fields": a["fields"] | {"qty": "10"},
            "version": 0,
        },
    )
    assert response.status_code == 200
    refreshed = client.get("/api/projects/test").json()["sheets"]
    assert screw(refreshed[2])["fields"]["qty"] == "4"
    assert screw(refreshed[0])["original"]["qty"] == "4"
