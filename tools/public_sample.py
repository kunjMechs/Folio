"""Build revision B of the bundled FloorPlanCAD sample and check the comparison.

A is an unmodified public sample. B carries three documented edits. Run offline:
    uv run python tools/public_sample.py
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FOLDER = Path("samples/public")
A = FOLDER / "FloorPlanCAD-0000-0009-A.png"
B = FOLDER / "FloorPlanCAD-0000-0009-B.png"
SOURCE = "https://huggingface.co/datasets/Voxel51/FloorPlanCAD/resolve/main/data/0000-0009.png"


def build():
    """Apply the edit log in expected.json. Pixel boxes are left, top, right, bottom."""
    expected = json.loads((FOLDER / "expected.json").read_text())
    if not A.exists():
        urllib.request.urlretrieve(SOURCE, A)
    assert hashlib.sha256(A.read_bytes()).hexdigest() == expected["a_sha256"]
    im = Image.open(A).convert("RGBA")
    edits = {e["type"]: e for e in expected["edits"]}
    moved = edits["Moved"]
    symbol = im.crop(moved["from"])
    draw = ImageDraw.Draw(im)
    draw.rectangle(moved["from"], fill="white")
    im.paste(symbol, moved["to"][:2])
    draw.rectangle(edits["Removed"]["from"], fill="white")
    draw.rectangle(edits["Added"]["to"], outline="black", width=5)
    im.save(B)
    return expected


def compare():
    """Exercise the real upload, queue, OCR and comparison routes in a throwaway schema."""
    from fastapi.testclient import TestClient

    from app import api, store, worker

    with store.temporary_workspace():
        client = TestClient(api.app)
        client.post("/api/login", json=api.ADMIN).raise_for_status()
        client.post(
            "/api/projects/Floor/revisions",
            files=[
                ("files", (A.name, A.read_bytes())),
                ("second", (B.name, B.read_bytes())),
            ],
        ).raise_for_status()
        while worker.step():
            pass
        project = client.get("/api/projects/Floor").json()
        assert all(s["state"] == "done" for s in project["sheets"])
        left, right = [s["id"] for s in project["sheets"]]
        res = client.get(f"/api/compare/{left}/{right}?confirmed=true")
        res.raise_for_status()
        return res.json()


def overlap(found, pixels, size=1000):
    """Intersection over union of a normalized detection and a labeled pixel box."""
    if not found:
        return 0
    l, t, r, b = (v / size for v in pixels)
    w = min(found[2], r) - max(found[0], l)
    h = min(found[3], b) - max(found[1], t)
    inter = max(0, w) * max(0, h)
    return inter / (
        (found[2] - found[0]) * (found[3] - found[1]) + (r - l) * (b - t) - inter
    )


def check(result, expected):
    regions = result["regions"]
    assert result["aligned"], "alignment rejected"
    assert sorted(r["type"] for r in regions) == sorted(
        e["type"] for e in expected["edits"]
    ), regions
    scores = {}
    for e in expected["edits"]:
        found = next(r for r in regions if r["type"] == e["type"])
        scores[e["type"]] = min(
            overlap(found[side], e[key])
            for side, key in (("a", "from"), ("b", "to"))
            if key in e
        )
        assert scores[e["type"]] >= 0.5, (e, found)
    return scores


if __name__ == "__main__":
    labels = build()
    outcome = compare()
    print("Visual changes", json.dumps(outcome["regions"]))
    print("Overlap with labeled boxes", check(outcome, labels))
    print(
        "Record changes",
        len(outcome["changes"]),
        "Separate OCR discrepancies",
        len(outcome["ocr_discrepancies"]),
    )
