from math import atan2, degrees, dist, hypot

import cv2 as cv
import numpy as np
import pymupdf as f

from .drawing import render, serialized


@serialized
def gray(row, lettering=False):
    """The sheet's linework with native text blanked, or with lettering=True where that text was."""
    im = cv.cvtColor(
        np.array(render(row["path"], row["page"], 1800)), cv.COLOR_RGB2GRAY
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
    # A larger turn or resize is a different sheet layout, not a scanning difference.
    # A rescan with wide margins shrinks when fitted to A's frame, hence the generous range.
    if not 0.6 < scale < 1.6 or abs(angle) > 15:
        return None
    return m


def visual(a, b, ignore):
    x, y = gray(a), gray(b)
    # Text is compared as records. A scan keeps its lettering as pixels, so the words a
    # vector sheet knows about are hidden on both sides before linework is compared.
    xt, yt = gray(a, True), gray(b, True)
    h, w = x.shape
    fail = {"regions": [], "aligned": False}
    if abs(y.shape[1] / y.shape[0] * h / w - 1) > 0.35:
        return fail
    # Fit B inside A's frame without stretching. A rescan on a larger or differently
    # proportioned canvas keeps its shapes, and the white remainder is marked unseen.
    fit = min(w / y.shape[1], h / y.shape[0])
    bw, bh = min(w, round(y.shape[1] * fit)), min(h, round(y.shape[0] * fit))
    full, grow = y, np.float32([[bw / y.shape[1], 0, 0], [0, bh / y.shape[0], 0]])

    def place(im):
        placed = np.full((h, w), 255, np.uint8)
        placed[:bh, :bw] = cv.resize(im, (bw, bh), interpolation=cv.INTER_AREA)
        return placed

    y = place(y)
    # Registration needs like against like: when only one side is a scan, both keep their text.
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
        # Warp B's own pixels once, so a rescan with margins is not blurred by two resizes.
        direct = m[:, :2] @ grow[:, :2]
        direct = np.hstack([direct, m[:, 2:]]).astype("float32")
        z = cv.warpAffine(full, direct, (w, h), borderValue=255, flags=cv.INTER_LINEAR)
        u = x.copy()
        # Ink that B's frame never covered after warping is unknown, not removed.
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
        # A pure shift left too much unexplained ink. Try a turned or resized scan.
        turned = similarity(ax, ay)
        if turned is not None:
            warped = cv.warpAffine(ay, turned, (w, h), borderValue=255)
            (ex, ey), _ = shift(ax, warped)
            turned[:, 2] -= (ex, ey)
            other = differences(turned)
            if not found or sum(map(len, other)) < sum(map(len, found)):
                m, found = turned, other
    if not found or len(found[0]) + len(found[1]) > 400:
        return fail
    old, new = found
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
    return {
        "regions": changes,
        "aligned": True,
        "offset": [float(-m[0, 2]) / w, float(-m[1, 2]) / h],
        # B to A in pixels of the comparison image, for overlays of turned or resized scans.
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
                # Whole-record changes keep their fields so callers need not parse the summary text.
                "record": None if status == "Changed" else (b or a)["fields"],
                "meaning": meaning(old, new)
                if status == "Changed" and (a or b)["kind"] == "callout"
                else None,
            }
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
