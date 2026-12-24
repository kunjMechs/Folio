"""Inspect a real valve parts list. Fetch locally. No Gemini calls."""

import hashlib
import subprocess
import sys
from pathlib import Path

import pymupdf as fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import itertools

from app.extract import extract

base = Path(".work/industry")
base.mkdir(parents=True, exist_ok=True)
src = base / "Dia-Flo_2022.pdf"
url = "https://www.craneengineering.net/hubfs/Dia-Flo_2022.pdf"
if not src.exists():
    subprocess.run(
        ["curl", "--proto", "=https", "--max-time", "90", "-fsSL", url, "-o", str(src)],
        check=True,
    )
if (
    hashlib.sha256(src.read_bytes()).hexdigest()
    != "23cb07969a684aac5d2b5a93198c9cdde26ffd503a3e754f4ae04991ce91dba2"
):
    raise ValueError("Expected a different public catalogue version")
dest = base / "Valve-p106.pdf"
with fitz.open(src) as doc, fitz.open() as page:
    page.insert_pdf(doc, from_page=105, to_page=105)
    page.save(dest, garbage=4)
rows = [r for r in extract(dest, 0) if r["kind"] == "bom"]
print("Located rows", len(rows), "of 20")
assert len(rows) == 20
assert all(
    0 <= r["box"][0] < r["box"][2] <= 1 and 0 <= r["box"][1] < r["box"][3] <= 1
    for r in rows
)
assert all(a["box"][3] <= b["box"][1] for a, b in itertools.pairwise(rows))
print(
    "Exact item numbers",
    sum(r["fields"]["item"] == str(i) for i, r in enumerate(rows, 1)),
    "of 20",
)
print(
    "Exact quantities",
    sum(
        r["fields"]["qty"] == ("4" if i in [4, 5] else "9" if i in [17, 18] else "1")
        for i, r in enumerate(rows, 1)
    ),
    "of 20",
)
print("Review names and quantities directly against", dest)
