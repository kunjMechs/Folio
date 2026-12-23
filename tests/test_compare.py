from test_import import *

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
