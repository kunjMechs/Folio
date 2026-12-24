import httpx

from app.vision import suggest


def test_throttle():
    attempts = []
    delays = []

    def handler(r):
        attempts.append(r)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"text":"M8"}'}]}}]},
        )

    assert (
        suggest(b"crop", "key", "model", httpx.MockTransport(handler), delays.append)
        == "M8"
    )
    assert delays == [2] and len(attempts) == 2


def test_local_config(monkeypatch, tmp_path):
    from app.vision import configuration

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=fixture-key\n")
    assert configuration() == ("fixture-key", "gemini-3.1-flash-lite")
    monkeypatch.setenv("GEMINI_MODEL", "custom")
    assert configuration() == ("fixture-key", "custom")


def test_bad_vision_responses():
    import pytest

    for result in ["{}", '{"text":false}', '{"text":""}']:

        def bad(r, result=result):
            return httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": result}]}}]}
            )

        with pytest.raises(ValueError):
            suggest(b"data", "test", "test", httpx.MockTransport(bad))


def test_offline_crop(client, monkeypatch):
    from test_import import upload

    from app import vision, worker

    monkeypatch.setattr(vision, "configuration", lambda: ("", ""))
    upload(client)
    assert worker.step()
    rec = client.get("/api/projects/test").json()["sheets"][0]["records"][0]
    assert client.post("/api/vision/" + str(rec["id"])).status_code == 503


def test_table_validation():
    import pytest

    from app.vision import read_table

    row = {"item": "1", "name": "Plate", "material": "Steel", "qty": "2"}
    seen = []

    def respond(req):
        import json

        seen.append(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps({"rows": [row]})}]}}
                ]
            },
        )

    args = [b"data", "key", "test", httpx.MockTransport(respond)]
    assert read_table(1, *args) == [row]
    with pytest.raises(ValueError):
        read_table(2, *args)
    row["qty"] = 3
    with pytest.raises(ValueError):
        read_table(1, *args)


def test_segmented_response():
    def handler(r):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"text":'}, {"text": '"±0.05"}'}]}}
                ]
            },
        )

    assert suggest(b"crop", "key", "model", httpx.MockTransport(handler)) == "±0.05"


def test_table_route(client, monkeypatch):
    from test_import import upload

    from app import store, vision, worker

    upload(client)
    worker.step()
    assert client.post("/api/table/1").status_code == 422
    with store.db() as d:
        import json

        for idx, row in enumerate(r for r in store.records(d, 1) if r["kind"] == "bom"):
            box = [0.022, (538 + idx * 30) / 680, 0.592, (568 + idx * 30) / 680]
            d.execute(
                "update records set method='Table OCR',box=%s where id=%s",
                (json.dumps(box), row["id"]),
            )
    calls = []
    monkeypatch.setattr(vision, "configuration", lambda: ("test", "test"))

    def read(n, crop, *args):
        calls.append(n)
        assert crop.startswith(b"\x89PNG")
        return [
            {"item": str(i), "name": "New", "qty": "10", "material": "Alloy"}
            for i in range(n)
        ]

    monkeypatch.setattr(vision, "read_table", read)
    for _ in range(2):
        reply = client.post("/api/table/1")
        assert reply.status_code == 200
        assert len(reply.json()) == 4
    assert calls == [4]
    assert "New" not in client.get("/api/projects/test").text


def test_retry_budget_and_long_wait():
    import pytest

    for status, delay, expected in [(503, 0, [1, 2]), (429, 120, [])]:
        pauses = []

        def handler(request, status=status, delay=delay):
            return httpx.Response(status, headers={"Retry-After": str(delay)})

        with pytest.raises(ValueError, match="Provider busy"):
            suggest(
                b"crop", "key", "model", httpx.MockTransport(handler), pauses.append
            )
        assert pauses == expected


def test_transient_connection_failure_does_not_lose_the_request():
    calls = []
    delays = []

    def handler(req):
        calls.append(req.content)
        if len(calls) == 1:
            raise httpx.ReadError("Connection lost", request=req)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"text":"S-4"}'}]}}]},
        )

    assert (
        suggest(b"crop", "key", "model", httpx.MockTransport(handler), delays.append)
        == "S-4"
    )
    assert delays == [1] and calls[0] == calls[1]


def test_throttle_date_is_respected(monkeypatch):
    import pytest

    from app import vision

    monkeypatch.setattr(vision.time, "time", lambda: 0)

    def handler(req):
        return httpx.Response(
            429, headers={"Retry-After": "Thu, 01 Jan 1970 00:01:30 GMT"}
        )

    delays = []
    with pytest.raises(ValueError, match="Provider busy"):
        suggest(b"crop", "key", "model", httpx.MockTransport(handler), delays.append)
    assert not delays
