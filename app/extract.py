import itertools
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pymupdf as fitz
from PIL import Image

from . import drawing
from .ocr import bounds, lines, read_signs, scan
from .parser import GDT, classify, covered, header, parse, title_hints
from .raster import (
    CIRCLED,
    balloons,
    frames,
    grid,
    outline_records,
    read_raster,
    resolve_digits,
    within,
)

__all__ = [
    "GDT",
    "balloons",
    "bounds",
    "classify",
    "doubt_rows",
    "extract",
    "frames",
    "grid",
    "parse",
    "read_signs",
    "resolve_digits",
    "scan",
    "subprocess",
    "title_hints",
]


def rings(p):
    """Small, roughly circular drawn paths: the outlines of item balloons."""
    out = []
    for d in p.get_drawings():
        box = d["rect"]
        centre, radius = (box.tl + box.br) / 2, (box.width + box.height) / 4
        ends = [
            q for item in d["items"] if item[0] in "cl" for q in (item[1], item[-1])
        ]
        if (
            len(ends) == 2 * len(d["items"]) >= 8
            and 2 < radius < 0.04 * p.cropbox.width
            and all(abs(abs(q - centre) - radius) < 0.15 * radius for q in ends)
        ):
            out.append(box)
    return out


def follows(p, q):
    p, q = ([int(n) for n in i.split(".")] for i in (p, q))
    n = len(q)
    return q == [*p, 1] or (
        n <= len(p) and q[:-1] == p[: n - 1] and q[-1] == p[n - 1] + 1
    )


def doubt_rows(rows):
    parts = [r for r in rows if r["kind"] == "bom" and r["method"].endswith("OCR")]
    for r in parts:
        material = r["fields"]["material"].strip()
        if material not in ("", "-") and not re.search(r"[^\W_]", material):
            r["flag"] = True
    numbered = [r for r in parts if re.fullmatch(r"\d+(?:\.\d+)*", r["fields"]["item"])]
    numbered.sort(key=lambda r: r["box"][1])
    items = [r["fields"]["item"] for r in numbered]
    for order in (1, -1):
        steps = [follows(*pair[::order]) for pair in itertools.pairwise(items)]
        if steps and steps.count(False) <= max(2, len(steps) // 4) and any(steps):
            for i, r in enumerate(numbered):
                around = steps[max(0, i - 1) : i + 1]
                if not any(around):
                    r["flag"] = True
            return


def extract(path, page):
    rows = read(path, page)
    doubt_rows(rows)
    for row in rows:
        if row["kind"] == "callout":
            row.setdefault("detail", classify(row["fields"]["text"]))
    return rows


def turn(box, count):
    l, t, r, b = box
    for _ in range(count % 4):
        l, t, r, b = 1 - b, l, 1 - t, r
    return [l, t, r, b]


def joined(ws, left):
    """Whether a modifier starting at left follows the last tolerance value directly."""
    return bool(ws) and ws[-1][4][-1:].isdigit() and abs(ws[-1][2] - left) < 0.003


def native(p):
    """Selectable words in the original table axes, the turn that rights them, and the righted words."""
    uw, uh = p.cropbox.width, p.cropbox.height
    ws = []
    directions = Counter()
    for block in p.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    dx, dy = line["dir"]
                    directions[
                        {(1, 0): 0, (0, -1): 1, (-1, 0): 2, (0, 1): 3}.get(
                            (round(dx), round(dy)), 0
                        )
                    ] += len(span["text"])
                    x, y, r, b = span["bbox"]
                    if span["text"].strip() in CIRCLED.values() and joined(ws, x / uw):
                        l, t, _, d, said = ws.pop()
                        ws.append((l, t, r / uw, d, said + span["text"].strip()))
                        continue
                    ws.append((x / uw, y / uh, r / uw, b / uh, span["text"].strip()))
    orientation = directions.most_common(1)[0][0] if directions else 0
    return ws, orientation, [(*turn(w[:4], orientation), w[4]) for w in ws]


def measured(p, ws):
    """Indexes of lone digits on a dimension line: one that ends in an arrowhead, or runs
    between two extension lines with nothing ruled on the far side of the digit."""
    digits = [i for i, w in enumerate(ws) if re.fullmatch(r"\d", w[4])]
    if not digits:
        return set()
    uw, uh = p.cropbox.width, p.cropbox.height
    heads, flat = [], []
    for d in p.get_drawings():
        box = d["rect"]
        if d.get("fill") is not None and max(box.width, box.height) < 0.02 * uw:
            heads.append(box + (-1, -1, 1, 1))
        for item in d["items"]:
            r = item[1]
            for a, b in (
                [item[1:3]]
                if item[0] == "l"
                else [(r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)]
                if item[0] == "re"
                else []
            ):
                if abs(a.y - b.y) < 0.5:
                    flat.append((0, a.y, *sorted((a.x, b.x))))
                elif abs(a.x - b.x) < 0.5:
                    flat.append((1, a.x, *sorted((a.y, b.y))))
    out = set()
    for i in digits:
        x0, y0, x1, y1 = ws[i][0] * uw, ws[i][1] * uh, ws[i][2] * uw, ws[i][3] * uh
        size = max(x1 - x0, y1 - y0)
        for axis, at, lo, hi in flat:
            along = (x0 + x1) / 2 if axis == 0 else (y0 + y1) / 2
            near, far = (y0, y1) if axis == 0 else (x0, x1)
            if hi - lo < 2 * size or not lo < along < hi:
                continue
            if not -0.3 * size < max(near - at, at - far) < size:
                continue
            ends = [(e, at) if axis == 0 else (at, e) for e in (lo, hi)]
            arrow = any(h.contains(e) for h in heads for e in ends)
            extended = all(
                any(
                    k != axis
                    and abs(c - e) < 1
                    and u - 1 <= at <= v + 1
                    and v - u > size
                    for k, c, u, v in flat
                )
                for e in (lo, hi)
            )
            celled = any(
                k == axis
                and u < along < v
                and abs(c - at) < 3.5 * size
                and (c - (near + far) / 2) * (at - (near + far) / 2) < 0
                for k, c, u, v in flat
            )
            if arrow or (extended and not celled):
                out.add(i)
    return out


def read(path, page):
    path = Path(path)
    if path.suffix != ".pdf":
        with Image.open(path) as im:
            W, H = im.size
        if W <= 5500 and H <= 6000:
            return read_raster(drawing.render(path, 0, 100000), (0, 0, 1, 1))
        whole = drawing.flat(path)

        def part(x0, y0, x1, y1):
            box = tuple(round(v) for v in (x0, y0, x1, y1))
            return np.array(whole.crop(box).convert("RGB"))

        return read_raster(drawing.render(path, 0, 5500), (0, 0, 1, 1), (W, H, part))
    with fitz.open(path) as doc:
        p = doc[page]
        w, h = p.rect.width, p.rect.height

        def norm(r):
            b = fitz.Rect(r) * p.rotation_matrix
            return (b.x0 / w, b.y0 / h, b.x1 / w, b.y1 / h)

        uw, uh = p.cropbox.width, p.cropbox.height
        ws, orientation, upright = native(p)

        def earlier():
            for q in range(page - 1, -1, -1):
                for g in lines(native(doc[q])[2]):
                    if header(g):
                        return header(g)[:2]

        circles = rings(p) if any(v[4][:1].isdigit() for v in ws) else []

        def rules():
            out = []
            for d in p.get_drawings():
                for item in d["items"]:
                    r = item[1]
                    for a, b in (
                        [item[1:3]]
                        if item[0] == "l"
                        else [(r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)]
                        if item[0] == "re"
                        else []
                    ):
                        l, t, r_, b_ = turn(
                            sorted((a.x / uw, b.x / uw))[:1]
                            + sorted((a.y / uh, b.y / uh))[:1]
                            + sorted((a.x / uw, b.x / uw))[1:]
                            + sorted((a.y / uh, b.y / uh))[1:],
                            orientation,
                        )
                        if r_ - l < 0.001:
                            out.append((l, t, b_))
            return out

        out = parse(
            upright,
            "Vector",
            [
                turn((c.x0 / uw, c.y0 / uh, c.x1 / uw, c.y1 / uh), orientation)
                for c in circles
            ],
            {upright[i] for i in measured(p, ws)},
            earlier,
            rules,
        )
        title_hints(upright, out)
        out = [
            r
            for r in out
            if not (
                r["kind"] == "callout"
                and r["flag"]
                and covered(r, [v for v in out if v["kind"] == "title"])
            )
        ]
        for row in out:
            row["box"] = [
                min(1, max(0, v))
                for v in turn(row["box"], p.rotation // 90 - orientation)
            ]
        if len(ws) < 15 and len(p.get_drawings()) > 150:
            extra = outline_records(
                drawing.render(path, page, 4420),
                [(*norm((x * uw, y * uh, r * uw, b * uh)), v) for x, y, r, b, v in ws],
                lambda: drawing.render(path, page, 3000),
            )
            px = int(max(4420, min(5500, w * 4.17)))
            found = frames(drawing.render(path, page, px), (0, 0, 1, 1), [])[0]
            extra = found + [
                row
                for row in extra
                if row["kind"] == "title"
                or not any(within([row["box"]], v["box"]) for v in found)
            ]
            for row in extra:
                if not any(
                    row["fields"] == prev["fields"]
                    and abs(row["box"][0] - prev["box"][0]) < 0.03
                    and abs(row["box"][1] - prev["box"][1]) < 0.03
                    for prev in out
                ):
                    out.append(row)
            if not ws or not p.get_image_info():
                return out
        areas = [norm(a["bbox"]) for a in p.get_image_info()] if ws else [(0, 0, 1, 1)]
        px = int(w * 4.17)
        for area in set(areas):
            l, t, r, b = area
            area = (max(0, l), max(0, t), min(1, r), min(1, b))
            l, t, r, b = area
            if r <= l or b <= t or (r - l) * (b - t) < 0.002:
                continue
            im = drawing.render(path, page, min(5500, max(3100, px)), area)
            fine = None
            if px > 5500:
                W, H = round((r - l) * px), round((b - t) * px * h / w)

                def crop(x0, y0, x1, y1, l=l, t=t, sx=(r - l) / W, sy=(b - t) / H):
                    box = (l + x0 * sx, t + y0 * sy, l + x1 * sx, t + y1 * sy)
                    return np.array(drawing.render(path, page, px, box))

                fine = (W, H, crop)
            out += read_raster(im, area, fine)
        return out


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]))))
