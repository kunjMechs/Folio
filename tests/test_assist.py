"""Cloud readings are opt-in, queued, sent as one crop and survive provider throttling."""

import base64
import io
import json

import httpx
from PIL import Image
from test_import import upload

from app import drawing, store, vision, worker

BOX = [0.60, 0.20, 0.72, 0.26]


def uncertain_record(client):
    upload(client)
    job = store.claim()
    row = {
        "kind": "callout",
        "fields": {"text": "Ø12 ?0.10"},
        "method": "OCR",
        "box": BOX,
        "flag": True,
    }
    assert store.finish(job, [row])
    with store.db() as d:
        return d.execute("select id,sheet from records").fetchone()


def reply(text):
    part = {"text": json.dumps({"text": text})}
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [part]}}]})


def test_nothing_is_sent_without_project_opt_in_or_key(client, monkeypatch):
    sent = []
    transport = httpx.MockTransport(lambda r: sent.append(r) or reply("x"))
    record = uncertain_record(client)
    monkeypatch.setattr(vision, "configuration", lambda: ("key", "model"))
    assert not worker.assist(transport)
    assert client.get(f"/api/vision/{record['id']}").status_code == 404
    monkeypatch.setattr(vision, "configuration", lambda: ("", "model"))
    assert client.put("/api/projects/test/assist", json={"enabled": True}).json() == {
        "assist": True,
        "queued": 1,
    }
    # Opted in but no key: local review continues and nothing leaves.
    assert not worker.assist(transport)
    assert sent == []


def test_throttled_reading_is_deferred_then_stored_once(client, monkeypatch):
    monkeypatch.setattr(vision, "configuration", lambda: ("key", "model"))
    record = uncertain_record(client)
    client.put("/api/projects/test/assist", json={"enabled": True})
    requests = []

    def provider(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, headers={"Retry-After": "90"})
        return reply("Ø12 ±0.10")

    transport = httpx.MockTransport(provider)
    assert worker.assist(transport)
    waiting = client.get(f"/api/vision/{record['id']}").json()
    assert waiting["state"] == "waiting" and waiting["calls"] == 1
    assert 80 < waiting["retry_in"] <= 90
    # Not due yet, so the worker leaves the provider alone.
    assert not worker.assist(transport) and len(requests) == 1
    with store.db() as d:
        d.execute("update suggestions set retry_at=0")
    assert worker.assist(transport)
    done = client.get(f"/api/vision/{record['id']}").json()
    assert (done["state"], done["text"], done["calls"]) == ("done", "Ø12 ±0.10", 2)
    assert not worker.assist(transport) and len(requests) == 2
    # The reading is a suggestion only. The record and its history are untouched.
    project = client.get("/api/projects/test").json()
    assert project["sheets"][0]["records"][0]["fields"] == {"text": "Ø12 ?0.10"}
    assert project["history"] == [] and project["suggestions"][0]["text"] == "Ø12 ±0.10"


def test_only_the_selected_crop_leaves_the_machine(client, monkeypatch):
    monkeypatch.setattr(vision, "configuration", lambda: ("key", "model"))
    record = uncertain_record(client)
    client.put("/api/projects/test/assist", json={"enabled": True})
    requests = []
    assert worker.assist(
        httpx.MockTransport(lambda r: requests.append(r) or reply("Ø12"))
    )
    (request,) = requests
    assert request.url.host == "generativelanguage.googleapis.com"
    parts = json.loads(request.content)["contents"][0]["parts"]
    images = [p["inline_data"] for p in parts if "inline_data" in p]
    assert len(images) == 1 and len(parts) == 2
    sent = base64.b64decode(images[0]["data"])
    with store.db() as d:
        sheet = store.sheet(d, record["sheet"])
    assert sent == drawing.evidence(sheet, BOX)
    # The crop covers the record's box plus a thin margin, never the sheet.
    crop = Image.open(io.BytesIO(sent))
    page = drawing.render(sheet["path"], sheet["page"], 2600)
    assert crop.width * crop.height < 0.03 * page.width * page.height
    assert "Fixture" not in request.content.decode() and "test" not in str(request.url)


def test_provider_that_stays_busy_ends_as_a_visible_failure(client, monkeypatch):
    monkeypatch.setattr(vision, "configuration", lambda: ("key", "model"))
    record = uncertain_record(client)
    client.put("/api/projects/test/assist", json={"enabled": True})
    transport = httpx.MockTransport(lambda r: httpx.Response(503))
    for _ in range(6):
        with store.db() as d:
            d.execute("update suggestions set retry_at=0")
        assert worker.assist(transport)
    failed = client.get(f"/api/vision/{record['id']}").json()
    assert failed["state"] == "failed" and failed["calls"] == 6
    assert not worker.assist(transport)
    # Extraction results stay complete and usable.
    assert client.get("/api/projects/test").json()["sheets"][0]["state"] == "done"
