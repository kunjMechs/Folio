"""Regression checks for review workflows beyond the shipped two-page example."""

from pathlib import Path

import pymupdf as fitz
import pytest
from test_import import upload

from app import drawing, store, worker
from app.compare import semantic
from app.extract import extract


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_vector_rotated_crop(tmp_path, angle):
    target = tmp_path / "cropped.pdf"
    with fitz.open("samples/Fixture-A.pdf") as d:
        p = d[0]
        p.set_cropbox(fitz.Rect(10, 10, 990, 670))
        p.set_rotation(angle)
        center = fitz.Point(150, 573) * p.rotation_matrix
        x, y = center.x / p.rect.width, center.y / p.rect.height
        d.save(target)
    rows = extract(target, 0)
    parts = [r for r in rows if r["kind"] == "bom"]
    assert len(parts) == 4
    l, t, u, v = parts[1]["box"]
    assert l < x < u and t < y < v and parts[1]["fields"]["qty"] == "4"
    assert any(r["fields"] == {"text": "Ø12 ±0.10"} for r in rows)
    assert (
        drawing.render(target, 0, 1500, tuple(parts[1]["box"]))
        .convert("L")
        .getextrema()[0]
        < 90
    )


def test_reordered_headers_and_compact_title(tmp_path):
    target = tmp_path / "mount.pdf"
    with fitz.open() as d:
        p = d.new_page(width=900, height=500)
        for i, row in enumerate(
            [
                ("POS.", "QTY", "DESCRIPTION", "SPEC"),
                ("01", "3", "Tube clamp", "A4"),
                ("02", "4", "Seal", "EPDM"),
            ]
        ):
            for x, value in zip((40, 145, 250, 490), row):
                p.insert_text((x, 300 + 24 * i), value)
        for y, txt in enumerate(["Part No.:WX-04", "Rev:B", "Drawn by:KM", "Units:mm"]):
            p.insert_text((690, 385 + 22 * y), txt)
        d.save(target)
    rows = extract(target, 0)
    assert [r["fields"] for r in rows if r["kind"] == "bom"] == [
        {"item": "01", "qty": "3", "name": "Tube clamp", "material": "A4"},
        {"item": "02", "qty": "4", "name": "Seal", "material": "EPDM"},
    ]
    assert {
        k: v for r in rows if r["kind"] == "title" for k, v in r["fields"].items()
    } == {"part": "WX-04", "revision": "B", "author": "KM", "units": "mm"}


def test_repeated_title_and_inserted_callout():
    def row(i, key, value, x):
        return {
            "id": i,
            "kind": "title" if key == "date" else "callout",
            "box": [x, 0.1, x + 0.02, 0.12],
            "fields": {key: value},
        }

    a = [
        row(1, "date", "2026", 0.1),
        row(2, "date", "2025", 0.3),
        row(3, "text", "Ø5", 0.4),
        row(4, "text", "Ø7", 0.46),
    ]
    b = [*a[:2], row(5, "text", "Ø8", 0.405), row(6, "text", "Ø5", 0.419), a[3]]
    changes = semantic(a, b)
    assert [(r["type"], r["new"]) for r in changes] == [("Check addition", "Ø8")]


def test_pair_atomic_and_empty_upload(client):
    a = ("files", ("a.pdf", Path("samples/Fixture-A.pdf").read_bytes()))
    url = "/api/projects/paired/revisions"
    r = client.post(url, files=[a, ("second", ("b.pdf", b"bad"))])
    assert r.status_code == 422
    assert not client.get("/api/projects").json()
    assert not list(store.ROOT.glob("*/*.pdf"))
    r = client.post(
        url,
        files=[a, ("second", ("b.pdf", Path("samples/Fixture-B.pdf").read_bytes()))],
    )
    assert r.status_code == 202
    assert len(client.get("/api/projects/paired").json()["revisions"]) == 2


def test_unordered_and_ambiguous_parents(client):
    upload(client)
    job = store.claim()
    rows = [
        {
            "kind": "bom",
            "fields": {"item": i, "name": "Part", "qty": "1", "material": "Steel"},
            "method": "Vector",
            "box": [0.1, 0.2, 0.4, 0.5],
        }
        for i in ("3.1", "3", "4", "4", "4.1")
    ]
    store.finish(job, rows)
    with store.db() as d:
        parts = store.records(d, job["sheet"])
    assert parts[0]["parent"] == parts[1]["id"]
    assert parts[4]["parent"] is None and parts[4]["flag"]


def test_invalid_coordinate_rolls_back(client):
    upload(client)
    job = store.claim()
    with pytest.raises(ValueError):
        store.finish(
            job,
            [
                {
                    "kind": "callout",
                    "fields": {"text": "R12"},
                    "box": [0.8, 0.5, 0.1, 0.7],
                    "method": "OCR",
                }
            ],
        )
    with store.db() as d:
        assert not store.records(d, job["sheet"])


def test_no_empty_audit(client):
    upload(client)
    worker.step()
    for who, reason, value in [
        ("  ", "x", "05"),
        ("reviewer", "   ", "05"),
        ("reviewer", "why", "01"),
    ]:
        r = client.patch(
            "/api/records/1",
            json={
                "fields": {"sheet": value},
                "version": 0,
                "reviewer": who,
                "reason": reason,
            },
        )
        assert r.status_code == 422
    assert not client.get("/api/projects/test").json()["history"]


def test_manual_evidence_and_report(client):
    upload(client)
    worker.step()
    body = {
        "fields": {"text": "Ø8 H7"},
        "kind": "callout",
        "reviewer": "A&B",
        "reason": "Missed by OCR",
        "box": [0.1, 0.2, 0.3, 0.4],
    }
    url = "/api/sheets/1/records"
    assert (
        client.post(url, json=body | {"box": [0.2, 0.5, 0.8, 1.1]}).status_code == 422
    )
    assert (
        client.post(url, json=body | {"fields": {"anything": "x"}}).status_code == 422
    )
    assert client.post("/api/sheets/2/records", json=body).status_code == 409
    r = client.post(url, json=body)
    assert r.status_code == 201
    i = r.json()["id"]
    assert client.get(f"/api/crop/{i}").status_code == 200
    project = client.get("/api/projects/test").json()
    assert project["history"][0]["record"] == i
    assert project["sheets"][0]["records"][-1]["original"] == {}
    html = client.get("/api/export/test/html?b=1").text
    assert "A&amp;B" in html and "Missed by OCR" in html and "Ø8 H7" in html
    assert client.post(url, json=body).status_code == 409


def test_pre_rotated_cad_text(tmp_path):
    target = tmp_path / "cad.pdf"
    with fitz.open("samples/Fixture-A.pdf") as original, fitz.open() as d:
        p = d.new_page(width=680, height=1000)
        p.show_pdf_page(p.rect, original, 0, rotate=90)
        p.set_rotation(90)
        d.save(target)
    rows = extract(target, 0)
    parts = [r for r in rows if r["kind"] == "bom"]
    assert len(parts) == 4 and parts[1]["fields"]["qty"] == "4"
    l, t, r, b = parts[1]["box"]
    assert l < 0.16 < r and t < 0.86 < b


def test_health_reports_queue_without_credentials(client, monkeypatch):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("GEMINI_API_KEY", "private-test-credential")
    upload(client)
    response = client.get("/api/health")
    assert response.status_code == 200
    info = response.json()
    assert not info["ocr"] and info["jobs"]["queued"] == 2
    assert "private-test-credential" not in response.text
    assert "test" not in response.text


def test_realistic_large_seam(tmp_path):
    # The word touches the end of the first 3800px tile.
    from PIL import Image

    from app.extract import scan

    canvas = Image.new("RGB", (7200, 3100), "white")
    with fitz.open() as doc:
        page = doc.new_page(width=420, height=85)
        page.insert_text((10, 46), "REVISION: B", fontsize=28)
        pix = page.get_pixmap()
        canvas.paste(
            Image.frombytes("RGB", (pix.width, pix.height), pix.samples), (3710, 830)
        )
    words = scan(canvas, (0, 0, 1, 1))
    assert [w[4] for w in words] == ["REVISION:", "B"]
    assert words[0][0] < 0.52 < words[0][2]


def test_bom_actual_diff_and_control():
    def rows(rev, page):
        return [
            r | {"id": i}
            for i, r in enumerate(extract(f"samples/Fixture-{rev}.pdf", page), 1)
        ]

    a, b = rows("A", 0), rows("B", 1)
    changes = semantic(a, b)
    assert sorted((r["field"], r["old"], r["new"]) for r in changes) == sorted(
        [
            ("material", "Aluminum", "Steel"),
            ("material", "Aluminum", "Steel"),
            ("qty", "4", "6"),
            ("revision", "A", "B"),
            ("date", "2026-05-02", "2026-05-12"),
            ("text", "Ø12 ±0.10", "Ø12 ±0.05"),
        ]
    )
    assert not semantic(a, list(reversed(a)))
    # A different issue date and revision are still changes on the detail page.
    assert {c["field"] for c in semantic(rows("A", 1), rows("B", 0))} == {
        "revision",
        "date",
        "material",
        "qty",
    }


def test_ocr_extra_on_identical_ink_is_not_a_revision(client):
    import io

    from PIL import Image, ImageDraw

    files = []
    for side in ("files", "second"):
        im = Image.new("RGB", (600, 400), "white")
        pen = ImageDraw.Draw(im)
        for x in range(4):
            pen.rectangle(
                (45 + x * 120, 25, 110 + x * 120, 360), outline="black", width=3
            )
        if side == "second":
            pen.rectangle((200, 220, 240, 265), outline="black", width=4)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        files.append((side, (side + ".png", buf.getvalue())))
    assert client.post("/api/projects/scan/revisions", files=files).status_code == 202
    store.finish(store.claim(), [])
    store.finish(
        store.claim(),
        [
            {
                "kind": "callout",
                "fields": {"text": "100"},
                "box": [0.02, 0.01, 0.22, 0.18],
                "method": "OCR",
            },
            {
                "kind": "callout",
                "fields": {"text": "Ø12"},
                "box": [0.28, 0.50, 0.49, 0.70],
                "method": "OCR",
            },
        ],
    )
    result = client.get("/api/compare/1/2?confirmed=true").json()
    assert [r["new"] for r in result["changes"]] == ["Ø12"]
    assert len(result["ocr_discrepancies"]) == 1
    assert (
        client.patch(
            "/api/records/1",
            json={
                "fields": {"text": "120"},
                "reviewer": "QA",
                "reason": "Checked",
                "version": 0,
            },
        ).status_code
        == 200
    )
    result = client.get("/api/compare/1/2?confirmed=true").json()
    assert len(result["changes"]) == 2


@pytest.mark.parametrize("fmt", ["pdf", "png"])
def test_seeded_feature_locations_and_source_boxes(fmt):
    from app.compare import visual

    # Coordinates from the mechanical drawing layout (1000 x 680).
    def box(x, y, w, h):
        return ((x - w) / 1000, (y - h) / 680, (x + w) / 1000, (y + h) / 680)

    def overlap(a, b):
        intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
            0, min(a[3], b[3]) - max(a[1], b[1])
        )
        return intersection / (
            sum((r[2] - r[0]) * (r[3] - r[1]) for r in (a, b)) - intersection
        )

    pages = []
    ignore = []
    for i, rev in enumerate("AB"):
        name = "Fixture-" + rev + ".pdf" if fmt == "pdf" else "Scan-" + rev + ".png"
        page = {"path": "samples/" + name, "page": i if fmt == "pdf" else 0}
        pages.append(page)
        records = extract(**page)
        ignore.extend(r["box"] for r in records if r["method"].endswith("OCR"))
        tolerance = next(r for r in records if "±" in r["fields"].get("text", ""))
        assert overlap(tolerance["box"], box(372, 193, 39, 9)) >= 0.5
        screw = next(r for r in records if r["fields"].get("item") == "2")
        assert overlap(screw["box"], box(238, 584, 204, 10)) >= 0.5
    expected = [
        ("Removed", box(304, 283, 31, 31), None),
        ("Moved", box(612, 283, 26, 26), box(656.8, 283, 26, 26)),
        ("Added", None, box(500, 171, 23, 23)),
        ("Added", None, box(500, 395, 23, 23)),
    ]
    remaining = visual(*pages, ignore)["regions"]
    for kind, a, b in expected:
        match = next(
            r
            for r in remaining
            if r["type"] == kind
            and all(
                (truth is None and r[k] is None)
                or (truth and r[k] and overlap(truth, r[k]) >= 0.5)
                for truth, k in [(a, "a"), (b, "b")]
            )
        )
        remaining.remove(match)
    assert not remaining


def test_evidence_report(client):
    client.post("/api/demo/Fixture")
    while worker.step():
        pass
    response = client.get("/api/export/Fixture/html?a=1&b=4")
    doc = response.text
    assert response.status_code == 200
    assert "4 visual changes" in doc and "6 record changes" in doc
    assert doc.index("Removed feature") < doc.index("Socket cap screw · Quantity")
    assert "Socket cap screw · Quantity" in doc and "4 → 6" in doc
    assert "None" not in doc and "feature  →" not in doc
    assert "Source region" in doc and "Revision B" in doc
    assert doc.count("data:image/png;base64,") == 17
