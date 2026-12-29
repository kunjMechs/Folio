from math import atan2, degrees, dist, hypot

import cv2 as cv
import numpy as np
import pymupdf as f

from .drawing import render, serialized


@serialized
def gray(row, lettering=False, width=1800):
    """The sheet's linework with native text blanked, or with lettering=True where that text was."""
    im = cv.cvtColor(
        np.array(render(row["path"], row["page"], width)), cv.COLOR_RGB2GRAY
    )
    text = np.zeros_like(im)
    if str(row["path"]).endswith(".pdf"):
        with f.open(row["path"]) as d:
            p = d[row["page"]]
            h, w = im.shape
            for word in p.get_text("words"):
                a = f.Rect(word[:4]) * p.rotation_matrix
                text[
                    max(0, int(a.y0 * h / p.rect.height) - 2) : int(
                        a.y1 * h / p.rect.height
                    )
                    + 2,
                    max(0, int(a.x0 * w / p.rect.width) - 2) : int(
                        a.x1 * w / p.rect.width
                    )
                    + 2,
                ] = 1
    if lettering == "kept":
        return im
    im[text > 0] = 255
    return text if lettering else im


def similarity(x, y):
    """Rotation, uniform scale and shift taking y onto x, or None when the match is weak."""
    orb = cv.ORB_create(5000)
    (ka, da), (kb, db) = (orb.detectAndCompute(im, None) for im in (x, y))
    if da is None or db is None:
        return None
    pairs = cv.BFMatcher(cv.NORM_HAMMING, crossCheck=True).match(db, da)
    if len(pairs) < 40:
        return None
    m, inliers = cv.estimateAffinePartial2D(
        np.float32([kb[i.queryIdx].pt for i in pairs]),
        np.float32([ka[i.trainIdx].pt for i in pairs]),
        method=cv.RANSAC,
        ransacReprojThreshold=2.5,
    )
    if m is None or inliers.sum() < 30 or inliers.mean() < 0.25:
        return None
    scale, angle = hypot(m[0, 0], m[1, 0]), degrees(atan2(m[1, 0], m[0, 0]))
    if not 0.6 < scale < 1.6 or abs(angle) > 15:
        return None
    return m


def size(row):
    with f.open(row["path"]) as d:
        r = d[row["page"]].rect
        return r.width, r.height


def agree(x, y):
    u, v = (x < 170).astype("uint8"), (y < 170).astype("uint8")
    grown = [cv.dilate(i, np.ones((5, 5), np.uint8)) for i in (u, v)]
    return min((u * grown[1]).sum() / u.sum(), (v * grown[0]).sum() / v.sum()) > 0.6


def near(p, q, gap=0.004):
    return (
        p[0] < q[2] + gap
        and q[0] < p[2] + gap
        and p[1] < q[3] + gap
        and q[1] < p[3] + gap
    )


FINE = 3


def fine(a, b, m, sheet, placed, ignore):
    w, h = (n * FINE for n in sheet)
    x, xt = gray(a, width=w), gray(a, True, w)
    y, yt = gray(b, width=w), gray(b, True, w)
    x, xt = (cv.resize(i, (w, h), interpolation=cv.INTER_NEAREST) for i in (x, xt))
    grow = np.diag([placed[0] * FINE / y.shape[1], placed[1] * FINE / y.shape[0]])
    direct = np.hstack([m[:, :2] @ grow, m[:, 2:] * FINE]).astype("float32")

    def warp(im, fill, how=cv.INTER_LINEAR):
        return cv.warpAffine(im, direct, (w, h), borderValue=fill, flags=how)

    z = warp(y, 255)
    small = [
        cv.resize(i, sheet, interpolation=cv.INTER_AREA).astype("float32")
        for i in (x, z)
    ]
    (dx, dy), _ = cv.phaseCorrelate(*small)
    if max(abs(dx), abs(dy)) <= 2:
        direct[:, 2] -= (dx * FINE, dy * FINE)
        z = warp(y, 255)
    words = cv.dilate(xt | warp(yt, 0, cv.INTER_NEAREST), np.ones((13, 13), np.uint8))
    seen = cv.erode(
        warp(np.ones_like(y), 0, cv.INTER_NEAREST), np.ones((25, 25), np.uint8)
    )
    for im in (x, z):
        im[(words > 0) | (seen == 0)] = 255
        for l, t, r, v in ignore:
            im[int(t * h) : int(v * h) + 1, int(l * w) : int(r * w) + 1] = 255
    u, z = (x < 170).astype("uint8"), (z < 170).astype("uint8")
    out = []
    for side, p, q in (("a", u, z), ("b", z, u)):
        delta = p * (1 - cv.dilate(q, np.ones((5, 5), np.uint8)))
        merged = cv.dilate(delta, np.ones((39, 39), np.uint8))
        for l, t, r, s, _ in cv.connectedComponentsWithStats(merged)[2][1:]:
            if delta[t : t + s, l : l + r].sum() >= 24:
                box = (l / w, t / h, (l + r) / w, (t + s) / h)
                out.append((side, [float(n) for n in box]))
    return out


def visual(a, b, ignore):
    x, y = gray(a), gray(b)
    xt, yt = gray(a, True), gray(b, True)
    h, w = x.shape
    fail = {"regions": [], "aligned": False}
    if abs(y.shape[1] / y.shape[0] * h / w - 1) > 0.35:
        return fail
    fit = min(w / y.shape[1], h / y.shape[0])
    bw, bh = min(w, round(y.shape[1] * fit)), min(h, round(y.shape[0] * fit))
    full, grow = y, np.float32([[bw / y.shape[1], 0, 0], [0, bh / y.shape[0], 0]])

    def place(im):
        placed = np.full((h, w), 255, np.uint8)
        placed[:bh, :bw] = cv.resize(im, (bw, bh), interpolation=cv.INTER_AREA)
        return placed

    y = place(y)
    mixed = bool(xt.any()) != bool(yt.any())
    ax, ay = (gray(a, "kept"), place(gray(b, "kept"))) if mixed else (x, y)
    if np.array_equal(x, y):
        return {"regions": [], "aligned": True}

    def shift(u, v):
        return cv.phaseCorrelate(u.astype("float32"), v.astype("float32"))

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

    def differences(m):
        """Unmatched ink on each side once B is warped onto A with the 2x3 matrix m."""
        direct = m[:, :2] @ grow[:, :2]
        direct = np.hstack([direct, m[:, 2:]]).astype("float32")
        z = cv.warpAffine(full, direct, (w, h), borderValue=255, flags=cv.INTER_LINEAR)
        u = x.copy()
        seen = cv.warpAffine(
            np.ones_like(full), direct, (w, h), borderValue=0, flags=cv.INTER_NEAREST
        )
        seen = cv.erode(seen, np.ones((9, 9), np.uint8))
        u[seen == 0] = z[seen == 0] = 255
        words = xt | cv.warpAffine(yt, direct, (w, h), flags=cv.INTER_NEAREST)
        if words.any():
            words = cv.dilate(words, np.ones((9, 9), np.uint8))
            u[words > 0] = z[words > 0] = 255
        for l, t, r, v in ignore:
            for im in [u, z]:
                im[
                    max(0, int(t * h) - 3) : int(v * h) + 3,
                    max(0, int(l * w) - 3) : int(r * w) + 3,
                ] = 255
        u, z = (u < 170).astype("uint8"), (z < 170).astype("uint8")
        return regions(u, z), regions(z, u)

    (dx, dy), score = shift(ax, ay)
    found = None
    if score >= 0.12 and abs(dx) <= w * 0.12 and abs(dy) <= h * 0.12:
        m = np.float32([[1, 0, -round(dx)], [0, 1, -round(dy)]])
        found = differences(m)
    if not found or len(found[0]) + len(found[1]) > 40:
        turned = similarity(ax, ay)
        if turned is not None:
            warped = cv.warpAffine(ay, turned, (w, h), borderValue=255)
            (ex, ey), _ = shift(ax, warped)
            turned[:, 2] -= (ex, ey)
            other = differences(turned)
            if not found or sum(map(len, other)) < sum(map(len, found)):
                m, found = turned, other
    ratio = size(b)[0] / size(a)[0] if xt.any() and yt.any() else 0
    if 0.9 < ratio < 1.1:
        crowded = not found or len(found[0]) + len(found[1]) > 40
        if crowded or abs(ratio - 1) > 1e-4:
            level = np.float32([[ratio * w / bw, 0, 0], [0, ratio * w / bw, 0]])
            if agree(x, cv.warpAffine(y, level, (w, h), borderValue=255)):
                other = differences(level)
                if not found or sum(map(len, other)) <= sum(map(len, found)):
                    m, found = level, other
    if not found or len(found[0]) + len(found[1]) > 400:
        return fail
    old, new = found
    taken = [box for box, *_ in old + new]
    back = cv.invertAffineTransform(m)

    def shifted(box):
        """Map a box from A's frame back onto B's own sheet."""
        l, t, r, v = box
        corners = np.float32(
            [[l * w, t * h], [r * w, t * h], [l * w, v * h], [r * w, v * h]]
        )
        px = corners @ back[:, :2].T + back[:, 2]
        lo, hi = px.min(0), px.max(0)
        return [
            min(1, max(0, float(lo[0] / bw))),
            min(1, max(0, float(lo[1] / bh))),
            min(1, max(0, float(hi[0] / bw))),
            min(1, max(0, float(hi[1] / bh))),
        ]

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
            changes.append({"type": "Moved", "a": box, "b": shifted(other)})
        else:
            changes.append({"type": "Removed", "a": box, "b": None})
    changes.extend({"type": "Added", "a": None, "b": shifted(n[0])} for n in new)
    level = abs(m[1, 0]) < 1e-6 and abs(m[0, 0] * bw / w - ratio) < 1e-4
    if level and len(changes) <= 40:
        for side, box in fine(a, b, m, (w, h), (bw, bh), ignore):
            if not any(near(box, t) for t in taken):
                changes.append(
                    {"type": "Removed", "a": box, "b": None}
                    if side == "a"
                    else {"type": "Added", "a": None, "b": shifted(box)}
                )
    return {
        "regions": changes,
        "aligned": True,
        "offset": [float(-m[0, 2]) / w, float(-m[1, 2]) / h],
        "transform": [[float(v) for v in row] for row in m],
        "turned": round(degrees(atan2(m[1, 0], m[0, 0])), 2),
        "scale": round(hypot(m[0, 0], m[1, 0]), 4),
    }


def meaning(old, new):
    """Say what a changed dimension text means: nominal moved, or limits tightened or loosened."""
    from .extract import classify

    u, v = classify(old), classify(new)
    if None in (u["nominal"], v["nominal"]):
        return None
    if u["unit"] != v["unit"] and u["unit"] and v["unit"]:
        return f"Unit changed from {u['unit']} to {v['unit']}"
    if u["nominal"] != v["nominal"]:
        return f"Nominal changed from {u['nominal']:g} to {v['nominal']:g}"
    bands = [
        None if None in (d["upper"], d["lower"]) else d["upper"] - d["lower"]
        for d in (u, v)
    ]
    if None in bands or bands[0] == bands[1]:
        return (
            "Nominal unchanged" if None in bands else "Limits shifted, band unchanged"
        )
    verb = "tightened" if bands[1] < bands[0] else "loosened"
    return f"Tolerance {verb} from {bands[0]:g} to {bands[1]:g} total, nominal {v['nominal']:g} unchanged"


def semantic(left, right, offset=(0, 0)):
    available = right.copy()
    out = []

    def add(a, b, k, old, new, status="Changed"):
        out.append(
            {
                "type": status,
                "kind": (a or b)["kind"],
                "field": k,
                "old": old,
                "new": new,
                "a": a and a["box"],
                "b": b and b["box"],
                "source": (b or a)["id"],
                "record": None if status == "Changed" else (b or a)["fields"],
                "meaning": meaning(old, new)
                if status == "Changed" and (a or b)["kind"] == "callout"
                else None,
            }
        )

    def distance(a, b):
        return dist([a["box"][i] + offset[i] for i in (0, 1)], b["box"][:2])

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
                (r for r in opts if distance(a, r) < 0.06),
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


def same_ink(x, y, box, result):
    m = result.get("transform", [[1, 0, 0], [0, 1, 0]])
    if abs(m[1][0]) > 1e-6 or abs(m[0][0] - 1) > 1e-6:
        return False
    dx, dy = result.get("offset", (0, 0))
    l, t, r, v = box
    pad = 0.004
    crops = []
    for s, (u, w) in ((x, (0, 0)), (y, (dx, dy))):
        area = (l + u - pad, t + w - pad, r + u + pad, v + w + pad)
        if min(area) < 0 or max(area) > 1:
            return False
        crop = np.array(render(s["path"], s["page"], 5000, area).convert("L"))
        crops.append(crop)
    a, b = crops
    if abs(a.shape[1] / b.shape[1] - 1) > 0.1 or abs(a.shape[0] / b.shape[0] - 1) > 0.1:
        return False
    k = 144 / (a.shape[0] * (v - t) / (v - t + 2 * pad))
    shape = (max(16, round(a.shape[1] * k)), max(16, round(a.shape[0] * k)))
    a, b = (cv.resize(i, shape, interpolation=cv.INTER_CUBIC) for i in (a, b))
    (ex, ey), _ = cv.phaseCorrelate(a.astype("float32"), b.astype("float32"))
    if max(abs(ex), abs(ey)) > 36:
        return False
    b = cv.warpAffine(b, np.float32([[1, 0, -ex], [0, 1, -ey]]), shape, borderValue=255)
    u, w = ((i[8:-8, 8:-8] < 170).astype("uint8") for i in (a, b))
    if min(u.sum(), w.sum()) < 300:
        return False
    grow = cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
    for p, q in ((u, w), (w, u)):
        delta = p * (1 - cv.dilate(q, grow))
        blobs = cv.connectedComponentsWithStats(delta)[2][1:]
        if len(blobs) and blobs[:, 4].max() > 15:
            return False
    return True


def separate_ocr_noise(x, y, records, changes, result=None):
    result = result or {}
    from math import ceil, floor

    from PIL import Image, ImageChops

    by_id = {r["id"]: r for r in records}
    candidates = [
        c
        for c in changes
        if (c["a"] is None or c["b"] is None)
        and by_id[c["source"]]["method"].endswith("OCR")
        and not by_id[c["source"]]["version"]
    ]
    offset = result.get("offset", (0, 0))
    noise = []
    for c in candidates:
        if by_id[c["source"]]["kind"] == "bom":
            continue
        box = c["a"] or [v - offset[i % 2] for i, v in enumerate(c["b"])]
        if same_ink(x, y, box, result):
            noise.append(c)
    changes = [c for c in changes if c not in noise]
    candidates = [c for c in candidates if c not in noise]
    if (
        not candidates
        or any(offset)
        or any(s["path"].endswith(".pdf") for s in (x, y))
        or (x["w"], x["h"]) != (y["w"], y["h"])
        or x["w"] * x["h"] > 24000000
    ):
        return changes, noise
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
