"""Score tolerance frames on NIST drawings rendered as scans. Labels were read by eye."""

import hashlib
import io
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

import httpx
import pymupdf as fitz
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import extract

ROOT = Path(".work/gdt")


def fetch(source):
    file = ROOT / "models.zip"
    if not file.exists():
        ROOT.mkdir(parents=True, exist_ok=True)
        r = httpx.get(source["url"], follow_redirects=True, timeout=120)
        file.write_bytes(r.raise_for_status().content)
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError("NIST archive changed. Check the labels before scoring.")
    return ZipFile(io.BytesIO(data))


def scan(pdf, page, quality):
    p = fitz.open(stream=pdf)[page].get_pixmap(dpi=300)
    b = io.BytesIO()
    Image.frombytes("RGB", (p.width, p.height), p.samples).save(
        b, "JPEG", quality=quality
    )
    return Image.open(b).convert("RGB")


def score(sheet, archive):
    im = scan(archive[sheet["file"]], sheet["page"], 80)
    rows = extract.frames(im, (0, 0, 1, 1), [])[0]
    found = Counter(r["fields"]["text"] for r in rows)
    want = Counter(sheet["frames"])
    symbols = Counter(t[0] for t in found.elements())
    return {
        "want": want.total(),
        "exact": (want & found).total(),
        "symbol": (symbols & Counter(t[0] for t in want.elements())).total(),
        "extra": max(0, found.total() - want.total()),
        "missed": list((want - found).elements()),
        "wrong": list((found - want).elements()),
    }


if __name__ == "__main__":
    source = json.loads(Path("samples/gdt.json").read_text())
    with fetch(source) as z:
        archive = {s["file"]: z.read(s["file"]) for s in source["sheets"]}
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda s: score(s, archive), source["sheets"]))
    for held in (False, True):
        total = Counter()
        for sheet, r in zip(source["sheets"], results, strict=True):
            if sheet["held_out"] != held:
                continue
            total.update({k: v for k, v in r.items() if isinstance(v, int)})
            if r["missed"] or r["wrong"]:
                print(sheet["file"], sheet["page"] + 1, r["missed"], r["wrong"])
        print(
            "held out" if held else "development",
            f"symbols {total['symbol']}/{total['want']}",
            f"whole frames {total['exact']}/{total['want']}",
            f"extra {total['extra']}",
        )
