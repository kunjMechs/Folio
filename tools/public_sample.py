"""Optional local-only FloorPlanCAD experiment, outside the release samples."""

import hashlib
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from app import store, worker, api

a = Path(".work/floor.png")
b = Path(".work/floor-edited.png")
a.parent.mkdir(exist_ok=True)
if not a.exists():
    urllib.request.urlretrieve(
        "https://huggingface.co/datasets/Voxel51/FloorPlanCAD/resolve/main/data/0000-0009.png",
        a,
    )
assert (
    hashlib.sha256(a.read_bytes()).hexdigest()
    == "32003a1be678207239376d6b70479f2df97df67762e938641865f89dc2132545"
)
im = Image.open(a).convert("RGBA")
ImageDraw.Draw(im).rectangle((480, 480, 540, 525), outline="black", width=5)
im.save(b)
# Exercise the actual upload, queue, OCR, comparison and export routes.
with TemporaryDirectory() as folder:
    store.ROOT = Path(folder)
    store.init()
    client = TestClient(api.app)
    upload = client.post(
        "/api/projects/Floor/revisions",
        files=[
            ("files", (a.name, a.read_bytes())),
            ("second", (b.name, b.read_bytes())),
        ],
    )
    upload.raise_for_status()
    while worker.step():
        pass
    project = client.get("/api/projects/Floor").json()
    assert all(s["state"] == "done" for s in project["sheets"])
    left, right = [s["id"] for s in project["sheets"]]
    res = client.get(f"/api/export/Floor/json?a={left}&b={right}&confirmed=true")
    res.raise_for_status()
    result = res.json()["comparison"]
    print("Visual changes", result["regions"])
    print(
        "Record changes",
        len(result["changes"]),
        "Separate OCR discrepancies",
        len(result["ocr_discrepancies"]),
    )
    assert result["aligned"] and len(result["regions"]) == 1
    change = result["regions"][0]
    assert change["type"] == "Added"
    l, t, r, v = change["b"]
    assert l <= 0.48 and t <= 0.48 and r >= 0.54 and v >= 0.525
    assert (0.06 * 0.045) / ((r - l) * (v - t)) >= 0.5
    assert not result["changes"]
