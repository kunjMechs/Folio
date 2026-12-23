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
