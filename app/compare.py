from math import dist

import cv2 as cv
import numpy as np
import pymupdf as f

from .drawing import render, serialized


@serialized
def gray(row):
    im = cv.cvtColor(
        np.array(render(row["path"], row["page"], 1800)), cv.COLOR_RGB2GRAY
    )
    if str(row["path"]).endswith(".pdf"):
        with f.open(row["path"]) as d:
            p = d[row["page"]]
            h, w = im.shape
            for word in p.get_text("words"):
                a = f.Rect(word[:4]) * p.rotation_matrix
                im[
                    max(0, int(a.y0 * h / p.rect.height) - 2) : int(
                        a.y1 * h / p.rect.height
                    )
                    + 2,
                    max(0, int(a.x0 * w / p.rect.width) - 2) : int(
                        a.x1 * w / p.rect.width
                    )
                    + 2,
                ] = 255
    return im


def visual(a, b, ignore):
    x, y = gray(a), gray(b)
    h, w = x.shape
    fail = {"regions": [], "aligned": False}
    if abs(y.shape[1] / y.shape[0] * h / w - 1) > 0.06:
        return fail
    y = cv.resize(y, (w, h))
    (dx, dy), score = cv.phaseCorrelate(x.astype("float32"), y.astype("float32"))
    if np.array_equal(x, y):
        return dict(regions=[], aligned=True)
    if score < 0.12 or abs(dx) > w * 0.12 or abs(dy) > h * 0.12:
        return fail
    dx, dy = round(dx), round(dy)
    z = cv.warpAffine(
        y, np.float32([[1, 0, -dx], [0, 1, -dy]]), (w, h), borderValue=255
    )
    for l, t, r, v in ignore:
        for im in [x, z]:
            im[
                max(0, int(t * h) - 3) : int(v * h) + 3,
                max(0, int(l * w) - 3) : int(r * w) + 3,
            ] = 255
    x = (x < 170).astype("uint8")
    z = (z < 170).astype("uint8")

    def regions(u, v):
        delta = u * (1 - cv.dilate(v, np.ones((5, 5), np.uint8)))
        merged = cv.dilate(delta, np.ones((13, 13), np.uint8))
        out = []
        for l, t, r, s, n in cv.connectedComponentsWithStats(merged)[2][1:]:
            l, t, r, s = map(int, (l, t, r, s))
            crop = delta[t : t + s, l : l + r]
            if crop.sum() < 16:
                continue
            out.append(
                (
                    [l / w, t / h, (l + r) / w, (t + s) / h],
                    cv.resize(crop, (36, 36), interpolation=cv.INTER_NEAREST),
                    r,
                    s,
                )
            )
        return out

    old, new = regions(x, z), regions(z, x)
    if len(old) + len(new) > 400:
        return fail

    def shifted(box):
        return [min(1, max(0, i + j)) for i, j in zip(box, [dx / w, dy / h] * 2)]

    changes = []
    for box, img, r, s in old:
        opts = [
            i
            for i, (_, im, w1, h1) in enumerate(new)
            if abs(w1 - r) <= max(3, r * 0.1)
            and abs(h1 - s) <= max(3, s * 0.1)
            and (img != im).mean() < 0.13
        ]
        if len(opts) == 1:
            other = new.pop(opts[0])[0]
            changes.append(dict(type="Moved", a=box, b=shifted(other)))
        else:
            changes.append(dict(type="Removed", a=box, b=None))
    changes.extend(dict(type="Added", a=None, b=shifted(n[0])) for n in new)
    return dict(regions=changes, aligned=True, offset=[dx / w, dy / h])


def semantic(left, right, offset=(0, 0)):
    available = right.copy()
    out = []

    def add(a, b, k, old, new, status="Changed"):
        out.append(
            dict(
                type=status,
                kind=(a or b)["kind"],
                field=k,
                old=old,
                new=new,
                a=a and a["box"],
                b=b and b["box"],
                source=(b or a)["id"],
            )
        )

    def distance(a, b):
        return dist([a["box"][i] + offset[i] for i in (0, 1)], b["box"][:2])

    # Reserve unchanged occurrences first. A nearby insertion must not steal a match.
    pending = []
    for a in left:
        matches = [
            r
            for r in available
            if r["kind"] == a["kind"]
            and a["fields"] == r["fields"]
            and (a["kind"] != "callout" or distance(a, r) < 0.12)
        ]
        if matches:
            available.remove(min(matches, key=lambda r: distance(a, r)))
        else:
            pending.append(a)
    for a in pending:
        f = a["fields"]
        kind = a["kind"]
        opts = [r for r in available if r["kind"] == kind]
        if kind == "title":
            opts = [r for r in opts if r["fields"].keys() == f.keys()]
        if kind == "bom":
            scope = f["item"].rpartition(".")[0]
            opts = [r for r in opts if r["fields"]["item"].rpartition(".")[0] == scope]
            byname = [
                r
                for r in opts
                if r["fields"]["name"].casefold() == f["name"].casefold()
            ]
            opts = byname or [r for r in opts if r["fields"]["item"] == f["item"]]
            if len(opts) > 1:
                opts = [r for r in opts if r["fields"]["item"] == f["item"]]
        if kind == "callout":
            opts = sorted(
                (r for r in opts if distance(a, r) < 0.12),
                key=lambda r: distance(a, r),
            )[:1]
        if len(opts) != 1:
            add(a, None, kind, " · ".join(f.values()), None, "Check removal")
            continue
        b = opts[0]
        available.remove(b)
        for k, v in f.items():
            new = b["fields"][k]
            if v.strip() != new.strip():
                add(a, b, k, v, new)
    for b in available:
        add(
            None, b, b["kind"], None, " · ".join(b["fields"].values()), "Check addition"
        )
    return out


def separate_ocr_noise(x, y, records, changes):
    """Only isolate one-sided, unedited OCR detections with unchanged source pixels."""
    from PIL import Image, ImageChops
    from math import floor, ceil

    by_id = {r["id"]: r for r in records}
    candidates = [
        c
        for c in changes
        if (c["a"] is None or c["b"] is None)
        and by_id[c["source"]]["method"].endswith("OCR")
        and not by_id[c["source"]]["version"]
    ]
    if (
        not candidates
        or any(s["path"].endswith(".pdf") for s in (x, y))
        or (x["w"], x["h"]) != (y["w"], y["h"])
        or x["w"] * x["h"] > 24000000
    ):
        return changes, []
    noise = []
    with Image.open(x["path"]) as a, Image.open(y["path"]) as b:
        for c in candidates:
            l, t, r, v = c["a"] or c["b"]
            w, h = a.size
            rect = (
                max(0, floor(l * w) - 3),
                max(0, floor(t * h) - 3),
                min(w, ceil(r * w) + 3),
                min(h, ceil(v * h) + 3),
            )
            delta = ImageChops.difference(
                a.crop(rect).convert("RGBA"), b.crop(rect).convert("RGBA")
            )
            if delta.getbbox(alpha_only=False) is None:
                noise.append(c)
    return [c for c in changes if c not in noise], noise
