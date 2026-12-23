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
