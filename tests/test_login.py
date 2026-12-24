"""Only a signed-in browser reaches projects. The server checks the login."""

import pytest
from fastapi.testclient import TestClient

from app import api, store


@pytest.fixture
def visitor():
    api.FAILED.clear()
    with store.temporary_workspace(), TestClient(api.app) as c:
        yield c
    api.FAILED.clear()


def attempt(client, email="admin@gmail.com", password="Admin@1234"):
    return client.post("/api/login", json={"email": email, "password": password})


@pytest.mark.parametrize(
    "path",
    [
        "/api/projects",
        "/api/session",
        "/api/health",
        "/docs",
        "/openapi.json",
        "//api/projects",
    ],
)
def test_everything_but_the_login_screen_needs_a_session(visitor, path):
    assert visitor.get(path).status_code == 401
    visitor.cookies.set("folio_session", "made-up")
    assert visitor.get(path).status_code == 401


def test_a_visitor_cannot_write_or_delete(visitor):
    files = {"files": ("a.pdf", b"%PDF-1.4")}
    assert visitor.post("/api/projects/x/revisions", files=files).status_code == 401
    assert visitor.delete("/api/projects/x").status_code == 401


def test_right_login_opens_a_protected_session(visitor):
    reply = attempt(visitor, email=" Admin@Gmail.com ")
    assert reply.status_code == 200
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert visitor.get("/api/session").status_code == 200
    assert visitor.get("/api/projects").status_code == 200


def test_cookie_is_https_only_when_the_site_is(visitor):
    visitor.base_url = "https://testserver"
    assert "secure" in attempt(visitor).headers["set-cookie"].lower()


@pytest.mark.parametrize(
    "email,password",
    [
        ("admin@gmail.com", "admin@1234"),
        ("other@gmail.com", "Admin@1234"),
        ("", ""),
        ("é", "é"),
    ],
)
def test_wrong_login_is_refused_without_saying_which_part(visitor, email, password):
    reply = attempt(visitor, email, password)
    assert reply.status_code == 401 and "set-cookie" not in reply.headers
    assert reply.json()["detail"] == "Email or password is incorrect."
    assert visitor.get("/api/projects").status_code == 401


def test_guessing_is_slowed_down_and_opens_again(visitor, monkeypatch):
    for _ in range(5):
        assert attempt(visitor, password="guess").status_code == 401
    assert attempt(visitor).status_code == 429
    now = api.time.time()
    monkeypatch.setattr(api.time, "time", lambda: now + 301)
    assert attempt(visitor).status_code == 200


def test_session_expires(visitor, monkeypatch):
    attempt(visitor)
    now = api.time.time()
    monkeypatch.setattr(api.time, "time", lambda: now + api.SESSION_SECONDS + 1)
    assert visitor.get("/api/projects").status_code == 401
