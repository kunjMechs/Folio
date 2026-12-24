"""A reviewer accepts an uncertain reading as correct without changing its value."""

from test_import import upload

from app import worker


def flagged(client):
    """The section heading on sheet 02 of the fixture is read with a flag."""
    upload(client, "Fixture-B.pdf")
    while worker.step():
        pass
    rows = [
        r
        for s in client.get("/api/projects/test").json()["sheets"]
        for r in s["records"]
    ]
    return next(r for r in rows if r["flag"]), next(r for r in rows if not r["flag"])


def body(row, **change):
    return {
        "version": row["version"],
        "reviewer": "R. Mehta",
        "reason": "Matches print",
    } | change


def test_confirm_clears_the_flag_and_keeps_the_value(client):
    row, _ = flagged(client)
    url = f"/api/records/{row['id']}/confirm"
    assert client.post(url, json=body(row)).status_code == 200
    project = client.get("/api/projects/test").json()
    after = next(
        r for s in project["sheets"] for r in s["records"] if r["id"] == row["id"]
    )
    assert after["flag"] == 0
    assert after["fields"] == row["fields"] and after["version"] == row["version"]


def test_confirm_is_recorded_with_reviewer_reason_and_source_box(client):
    row, _ = flagged(client)
    client.post(f"/api/records/{row['id']}/confirm", json=body(row))
    log = client.get("/api/projects/test").json()["history"][0]
    assert (log["record"], log["reviewer"], log["reason"]) == (
        row["id"],
        "R. Mehta",
        "Matches print",
    )
    assert log["old"] == log["new"] and log["box"] == row["box"]


def test_confirm_refuses_a_record_that_needs_no_review(client):
    row, plain = flagged(client)
    assert (
        client.post(f"/api/records/{plain['id']}/confirm", json=body(plain)).status_code
        == 409
    )
    # A second confirmation of the same record has nothing left to confirm.
    url = f"/api/records/{row['id']}/confirm"
    assert client.post(url, json=body(row)).status_code == 200
    assert client.post(url, json=body(row)).status_code == 409
    assert len(client.get("/api/projects/test").json()["history"]) == 1


def test_confirm_requires_a_reviewer_a_reason_and_the_current_version(client):
    row, _ = flagged(client)
    url = f"/api/records/{row['id']}/confirm"
    assert client.post(url, json=body(row, reviewer=" ")).status_code == 422
    assert client.post(url, json=body(row, reason="")).status_code == 422
    assert (
        client.post(url, json=body(row, version=row["version"] + 1)).status_code == 409
    )
    assert client.post("/api/records/999999/confirm", json=body(row)).status_code == 404
    assert client.get("/api/projects/test").json()["history"] == []


def test_report_names_a_confirmation_instead_of_an_empty_change(client):
    row, _ = flagged(client)
    client.post(f"/api/records/{row['id']}/confirm", json=body(row))
    page = client.get("/api/export/test/html").text
    assert "Confirmed as read" in page and "R. Mehta" in page


WHO = {"reviewer": "R. Mehta", "reason": "Value repeats in the note"}


def anchors(client, row):
    return next(
        r["anchors"]
        for s in client.get("/api/projects/test").json()["sheets"]
        for r in s["records"]
        if r["id"] == row["id"]
    )


def test_a_further_source_region_can_be_removed_again(client):
    _, row = flagged(client)
    url = f"/api/records/{row['id']}/anchors"
    for left in (0.1, 0.3):
        box = [left, 0.1, left + 0.1, 0.2]
        assert (
            client.post(url, json={"sheet": row["sheet"], "box": box} | WHO).status_code
            == 201
        )
    assert client.request("DELETE", url + "/0", json=WHO).status_code == 200
    assert [a["box"][0] for a in anchors(client, row)] == [0.3]
    # Nothing at that position, and the record's own region is not an anchor.
    assert client.request("DELETE", url + "/1", json=WHO).status_code == 404
    assert (
        client.request("DELETE", "/api/records/999999/anchors/0", json=WHO).status_code
        == 404
    )
    assert len(anchors(client, row)) == 1


def test_source_regions_are_logged_with_who_why_and_where(client):
    _, row = flagged(client)
    url = f"/api/records/{row['id']}/anchors"
    box = [0.1, 0.1, 0.2, 0.2]
    client.post(url, json={"sheet": row["sheet"], "box": box} | WHO)
    client.request("DELETE", url + "/0", json=WHO)
    removed, added = client.get("/api/projects/test").json()["history"]
    assert (added["action"], removed["action"]) == ("source_added", "source_removed")
    for log in (added, removed):
        assert (log["record"], log["reviewer"], log["box"]) == (
            row["id"],
            "R. Mehta",
            box,
        )
        assert log["old"] == log["new"]
    page = client.get("/api/export/test/html").text
    assert "Source region added" in page and "Source region removed" in page


def test_source_regions_need_a_reviewer_and_a_reason(client):
    _, row = flagged(client)
    url = f"/api/records/{row['id']}/anchors"
    region = {"sheet": row["sheet"], "box": [0.1, 0.1, 0.2, 0.2]}
    assert client.post(url, json=region).status_code == 422
    assert client.post(url, json=region | WHO | {"reason": " "}).status_code == 422
    assert anchors(client, row) == []
    client.post(url, json=region | WHO)
    assert client.request("DELETE", url + "/0").status_code == 422
    assert (
        client.request("DELETE", url + "/0", json=WHO | {"reviewer": ""}).status_code
        == 422
    )
    assert len(anchors(client, row)) == 1
    assert len(client.get("/api/projects/test").json()["history"]) == 1


def test_history_names_what_the_reviewer_did(client):
    row, plain = flagged(client)
    client.post(f"/api/records/{row['id']}/confirm", json=body(row))
    client.patch(
        f"/api/records/{plain['id']}",
        json=body(plain, fields={k: v + "x" for k, v in plain["fields"].items()}),
    )
    edit, confirm = client.get("/api/projects/test").json()["history"]
    assert (edit["action"], confirm["action"]) == ("edit", "confirm")
