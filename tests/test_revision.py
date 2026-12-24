"""Two revisions are compared as packages: every sheet paired, summarized and gated."""

from pathlib import Path

from test_import import upload

from app import store, worker


def both(client):
    upload(client)
    upload(client, "Fixture-B.pdf")
    while worker.step():
        pass
    return [r["id"] for r in client.get("/api/projects/test").json()["revisions"]]


def test_reordered_sheets_pair_by_sheet_number_and_summarize(client):
    a, b = both(client)
    result = client.get(f"/api/revisions/{a}/{b}/changes").json()
    # B lists its sheets in the other order. Pairing follows the printed sheet number.
    assert [(p["a"], p["b"], p["basis"]) for p in result["pairs"]] == [
        (1, 4, "sheet number"),
        (2, 3, "sheet number"),
    ]
    assert all(p["status"] == "compared" and p["aligned"] for p in result["pairs"])
    assert result["complete"] and not result["added_sheets"] + result["removed_sheets"]
    plan = result["pairs"][0]
    assert sorted(r["type"] for r in plan["regions"]) == [
        "Added",
        "Added",
        "Moved",
        "Removed",
    ]
    changed = {(c["field"], c["old"], c["new"]) for c in plan["changes"]}
    assert ("qty", "4", "6") in changed and ("material", "Aluminum", "Steel") in changed
    assert ("text", "Ø12 ±0.10", "Ø12 ±0.05") in changed
    assert result["summary"]["Moved"] == 1 and result["summary"]["Changed"] >= 6


def test_reviewer_confirmation_overrides_and_is_remembered(client):
    a, b = both(client)
    assert client.put("/api/pairings", json={"a": 1, "b": 3}).status_code == 200
    pairs = client.get(f"/api/revisions/{a}/{b}/changes").json()["pairs"]
    assert [(p["a"], p["b"], p["basis"]) for p in pairs] == [
        (1, 3, "confirmed"),
        (2, 4, "position"),
    ]
    # The confirmed mismatch compares. The leftover pair still needs a decision.
    assert [p["status"] for p in pairs] == ["compared", "confirm"]
    assert client.get("/api/compare/1/3").status_code == 200
    assert client.put("/api/pairings", json={"a": 1, "b": 2}).status_code == 422
    assert client.delete("/api/pairings/1/3").status_code == 204
    assert client.get("/api/compare/1/3").status_code == 409


def test_unfinished_and_extra_sheets_keep_the_summary_incomplete(client):
    upload(client)
    upload(client, "Fixture-B.pdf")
    for _ in range(3):
        worker.step()
    a, b = [r["id"] for r in client.get("/api/projects/test").json()["revisions"]]
    result = client.get(f"/api/revisions/{a}/{b}/changes").json()
    assert not result["complete"]
    # Sheet 4 is still queued, so its pair waits while the other is already compared.
    assert [p["status"] for p in result["pairs"]] == ["processing", "compared"]
    worker.step()
    client.post(
        "/api/projects/test/revisions",
        files=[("files", ("Heldout.pdf", Path("samples/Heldout.pdf").read_bytes()))],
    )
    while worker.step():
        pass
    c = client.get("/api/projects/test").json()["revisions"][-1]["id"]
    result = client.get(f"/api/revisions/{a}/{c}/changes").json()
    assert (
        len(result["removed_sheets"]) == 1 and result["summary"]["Sheet removed"] == 1
    )


def test_parts_row_moved_to_another_sheet_is_one_change(client):
    a, b = both(client)
    row = {
        "kind": "bom",
        "method": "Manual",
        "box": [0.1, 0.1, 0.3, 0.15],
        "fields": {"item": "9", "name": "Shim", "qty": "2", "material": "Brass"},
    }
    with store.db() as d:
        store.add(d, 1, row)  # sheet 01 of A
        store.add(d, 3, row)  # sheet 02 of B
    result = client.get(f"/api/revisions/{a}/{b}/changes").json()
    shim = [
        c
        for p in result["pairs"]
        for c in p["changes"]
        if (c["record"] or {}).get("name") == "Shim"
    ]
    assert [c["type"] for c in shim] == ["Moved to another sheet"]
    assert shim[0]["b_sheet"] == 3 and shim[0]["a"] and shim[0]["b"]


def test_summary_counts_a_repeated_value_once_and_explains_the_tolerance(client):
    a, b = both(client)
    result = client.get(f"/api/revisions/{a}/{b}/changes").json()
    # Material, revision, date and quantity repeat on both sheets. They are six changes, not eleven.
    assert result["summary"]["Changed"] == 6
    repeats = [c for p in result["pairs"] for c in p["changes"] if c["repeat"]]
    assert len(repeats) == 5
    bore = next(
        c for p in result["pairs"] for c in p["changes"] if c["kind"] == "callout"
    )
    assert (
        bore["meaning"]
        == "Tolerance tightened from 0.2 to 0.1 total, nominal 12 unchanged"
    )


def test_identical_reimport_is_noticed_and_other_projects_are_refused(client):
    assert upload(client).json()["notices"] == []
    again = upload(client).json()
    assert again["notices"] == [
        "Fixture-A.pdf is byte-identical to a file in revision A."
    ]
    while worker.step():
        pass
    a, b = [r["id"] for r in client.get("/api/projects/test").json()["revisions"]]
    same = client.get(f"/api/revisions/{a}/{b}/changes").json()
    assert same["identical"] and same["summary"] == {}
    other = client.post(
        "/api/projects/other/revisions",
        files=[("files", ("Heldout.pdf", Path("samples/Heldout.pdf").read_bytes()))],
    ).json()["revision_id"]
    assert client.get(f"/api/revisions/{a}/{other}/changes").status_code == 422
    assert client.get("/api/projects/nope/bom").status_code == 404
    assert client.get("/api/projects/nope/callouts").status_code == 404


def test_unknown_or_foreign_requests_are_refused(client):
    a = upload(client).json()["revision_id"]
    other = client.post(
        "/api/projects/other/revisions",
        files=[("files", ("Heldout.pdf", Path("samples/Heldout.pdf").read_bytes()))],
    ).json()["revision_id"]
    while worker.step():
        pass
    assert client.get("/api/projects/nope").status_code == 404
    assert client.get("/api/projects/test/callouts?type=bogus").status_code == 422
    mine = client.get("/api/projects/test").json()["sheets"][0]["id"]
    theirs = client.get("/api/projects/other").json()["sheets"][0]["id"]
    assert a and other
    assert client.get(f"/api/compare/{mine}/{theirs}?confirmed=true").status_code == 422


def test_pairing_order_and_missing_sheet_attempts(client):
    a, b = both(client)
    sheets = client.get("/api/projects/test").json()["sheets"]
    first = next(s["id"] for s in sheets if s["revision"] == a)
    second = next(s["id"] for s in sheets if s["revision"] == b)
    assert client.put("/api/pairings", json={"a": second, "b": first}).json() == {
        "a": first,
        "b": second,
    }
    assert client.get("/api/sheets/999999/attempts").status_code == 404
