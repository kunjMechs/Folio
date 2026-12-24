"""Find feature control frames on a scan and name their characteristic symbol by shape."""

import itertools

import cv2 as cv
import numpy as np

SIZE = 48
CLOSE = 3.4
CLEAR = 0.45


def line(*points):
    out = []
    for (x, y), (u, v) in itertools.pairwise(points):
        n = max(2, int(np.hypot(u - x, v - y) * 40))
        out.append(np.linspace((x, y), (u, v), n))
    return np.concatenate(out)


def arc(x, y, r, start=0, stop=360):
    a = np.radians(np.linspace(start, stop, max(12, int(r * abs(stop - start) * 0.7))))
    return np.stack([x + r * np.cos(a), y + r * np.sin(a)], 1)


def arrow(x, y, u, v, head=0.0, barb=2.7):
    parts = [line((x, y), (u, v))]
    if head:
        a = np.arctan2(v - y, u - x)
        for turn in (barb, -barb):
            parts.append(
                line((u, v), (u + head * np.cos(a + turn), v + head * np.sin(a + turn)))
            )
    return np.concatenate(parts)


def shapes():
    out = []

    def add(symbol, *parts):
        out.append((symbol, np.concatenate(parts)))

    for lean in (0.2, 0.3, 0.45):
        add("⏥", line((lean, 0), (1.3, 0), (1.3 - lean, 0.6), (0, 0.6), (lean, 0)))
    add("○", arc(0, 0, 0.5))
    for inner in (0.2, 0.28, 0.35):
        add("◎", arc(0, 0, 0.5), arc(0, 0, inner))
    for r in (0.24, 0.3, 0.36):
        add("⌖", arc(0, 0, r), line((-0.5, 0), (0.5, 0)), line((0, -0.5), (0, 0.5)))
    for lean in (0.25, 0.4):
        for r in (0.24, 0.3, 0.36):
            gap = r * np.hypot(1, lean)
            add(
                "⌭",
                arc(0, 0, r),
                line((-gap - lean / 2, 0.5), (-gap + lean / 2, -0.5)),
                line((gap - lean / 2, 0.5), (gap + lean / 2, -0.5)),
            )
    for a in (0, 15, 30):
        add("⌒", arc(0, 0, 0.5, 180 + a, 360 - a))
        ends = arc(0, 0, 0.5, 180 + a, 360 - a)
        add("⌓", ends, line(tuple(ends[0]), tuple(ends[-1])))
    for h in (0.6, 0.8, 1.0):
        add("⊥", line((-0.5, 0), (0.5, 0)), line((0, 0), (0, -h)))
    for h in (0.4, 0.55, 0.75, 1.0):
        for reach in (0.7, 1):
            add("∠", line((reach, -h), (0, 0), (1, 0)))
    for lean in (0, 0.25, 0.45):
        for gap in (0.18, 0.25, 0.4):
            add("∥", line((0, 1), (lean, 0)), line((gap, 1), (gap + lean, 0)))
    for gap in (0.2, 0.3):
        for half in (0.25, 0.35):
            add(
                "⌯",
                line((-0.5, 0), (0.5, 0)),
                line((-half, gap), (half, gap)),
                line((-half, -gap), (half, -gap)),
            )
    for rise in (0.7, 1.0, 1.4):
        for head, barb in ((0.2, 2.7), (0.35, 2.7), (0.2, 2.36), (0.45, 2.36)):
            add("↗", arrow(0, rise, 1, 0, head, barb))
        for head in (0, 0.2, 0.35):
            for gap in (0.35, 0.5):
                pair = [arrow(x, rise, x + 0.8, 0, head) for x in (0, gap)]
                add("⌰", *pair, line((0, rise), (gap, rise)))
                if head:
                    add("⌰", *pair)
    return [(s, unit(p), aspect(p)) for s, p in out]


def aspect(p):
    w, h = np.ptp(p, 0)
    return w / max(h, 1e-6)


def unit(p):
    return (p - p.min(0)) / np.maximum(np.ptp(p, 0), 1e-6) * SIZE


def thin(ink):
    """Reduce strokes to one pixel (Guo and Hall)."""
    a = np.pad(ink.astype(bool), 1)
    around = ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1))
    while True:
        before = a.sum()
        for step in (0, 1):
            n, ne, e, se, s, sw, w, nw = (np.roll(a, v, (0, 1)) for v in around)
            crossings = (
                (~n & (ne | e)).astype(int)
                + (~e & (se | s))
                + (~s & (sw | w))
                + (~w & (nw | n))
            )
            near = np.minimum(
                (nw | n).astype(int) + (ne | e) + (se | s) + (sw | w),
                (n | ne).astype(int) + (e | se) + (s | sw) + (w | nw),
            )
            held = (n | ne | ~se) & e if step else (s | sw | ~nw) & w
            a &= ~((crossings == 1) & (near >= 2) & (near <= 3) & ~held)
        if a.sum() == before:
            return a[1:-1, 1:-1]


TEMPLATES = shapes()


def symbol(ink):
    """The characteristic whose strokes lie closest to this ink, or None when none is clear."""
    ys, xs = np.where(ink)
    if len(xs) < 12:
        return None
    ink = ink[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    h, w = ink.shape
    if w > 6 * h and ink.mean() > 0.7:
        return "⏤"
    if ink.mean() > 0.6 or min(w, h) < 5:
        return None
    k = 64 / max(w, h)
    ink = cv.resize(
        ink.astype("uint8") * 255, None, fx=k, fy=k, interpolation=cv.INTER_AREA
    )
    ys, xs = np.where(thin(ink > 110))
    p = np.stack([xs, ys], 1).astype(float)
    if len(p) < 12:
        return None
    ratio, p = aspect(p), unit(p)
    best = {}
    for name, q, shape in TEMPLATES:
        bend = abs(np.log(ratio / shape))
        if bend > 0.7:
            continue
        d = np.hypot(*(p[:, None] - q[None]).transpose(2, 0, 1))
        a, b = d.min(1), d.min(0)
        gap = (
            (a.mean() + b.mean()) / 2
            + 0.25 * (np.quantile(a, 0.95) + np.quantile(b, 0.95)) / 2
            + 2 * bend
        )
        best[name] = min(gap, best.get(name, 99))
    if not best:
        return None
    ranked = sorted(best, key=best.get)
    if best[ranked[0]] > CLOSE:
        return None
    if len(ranked) > 1 and best[ranked[1]] - best[ranked[0]] < CLEAR:
        return None
    return ranked[0]


def runs(gray):
    """Rows of adjoining ruled cells, each cell as x, y, w, h. A leader that touches one does no harm."""
    white = (gray >= 200).astype("uint8")
    labels, stats = cv.connectedComponentsWithStats(white, connectivity=4)[1:3]
    top = 0.05 * max(gray.shape)
    cells = []
    for i, (x, y, w, h, n) in enumerate(stats):
        if not i or not (24 <= h <= top and 0.6 * h < w < 14 * h) or n < 0.25 * w * h:
            continue
        part = (labels[y : y + h, x : x + w] == i).astype("uint8")
        edge = max(
            cv.findContours(part, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0],
            key=cv.contourArea,
        )
        if cv.contourArea(edge) > 0.93 * (w - 1) * (h - 1):
            cells.append((int(x), int(y), int(w), int(h)))
    cells.sort()
    out, used = [], set()
    for first in cells:
        if first in used:
            continue
        row = [first]
        while True:
            x, y, w, h = row[-1]
            follow = [
                c
                for c in cells
                if 0 <= c[0] - x - w <= max(6, 0.25 * h)
                and abs(c[1] - y) <= 0.1 * h
                and abs(c[3] - h) <= 0.1 * h
            ]
            if not follow:
                break
            row.append(follow[0])
        if len(row) > 1:
            used.update(row)
            out.append(row)
    return out


def marks(gray, cell):
    """Dark strokes inside a cell, without the ruling, as a mask and one box per stroke group."""
    x, y, w, h = cell
    ink = (gray[y : y + h, x : x + w] < 160).astype("uint8")
    count, labels, stats = cv.connectedComponentsWithStats(ink, connectivity=8)[:3]
    keep = [i for i in range(1, count) if stats[i][4] >= max(4, 0.0006 * h * h)]
    return np.isin(labels, keep), sorted(
        tuple(int(v) for v in stats[i][:4]) for i in keep
    )
