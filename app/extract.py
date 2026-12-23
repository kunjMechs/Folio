import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import cv2 as cv
import numpy as np
import pymupdf as fitz

from . import drawing, store


def read_signs(gray, x, y, right, bottom, guess):
    """Require evidence in the glyph before resolving ambiguous OCR punctuation."""
    if not re.search(r"\d", guess) or bottom - y < 10:
        return guess
    crop = gray[y:bottom, x:right]
    ink = (crop < 155).astype("uint8")
    labels = cv.connectedComponentsWithStats(ink)[2][1:]
    height, width = ink.shape
    if re.fullmatch(r"[@QO09Øø]\d+(?:\.\d+)?", guess):
        # A diameter slash cuts the counter into two enclosed holes.
        expanded = (
            gray[y:bottom, max(0, int(x) - int(height * 0.18)) : right] < 155
        ).astype("uint8")
        for l, t, w, h, n in cv.connectedComponentsWithStats(expanded)[2][1:]:
            if l > height * 0.25 or h < height * 0.52 or w < h * 0.68:
                continue
            glyph = expanded[t : t + h, l : l + w]
            holes = cv.connectedComponentsWithStats(
                1 - np.pad(glyph, 1), connectivity=4
            )[2][2:]
            big = [(i, j) for i, j, u, v, s in holes if s > w * h * 0.045]
            if len(big) == 2 and (big[0][0] - big[1][0]) * (big[0][1] - big[1][1]) > 0:
                guess = "Ø" + guess[1:]
    # Restrict the crossbar test to character-height ink. Extension lines
    # and adjacent arrowheads sometimes inflate the Tesseract word boundary.
    if guess.count(".") == 2:
        sizes = [
            h for l, t, w, h, n in labels if h >= height * 0.25 and 0.17 < w / h < 1.25
        ]
        if sizes:
            unit = float(np.median(sizes))
            for l, t, w, h, n in labels:
                if not (0.6 * unit < w < 1.18 * unit and 0.8 * unit < h < 1.15 * unit):
                    continue
                glyph = ink[t : t + h, l : l + w]
                bars = np.where(glyph.mean(axis=1) > 0.78)[0]
                if len(bars) < 2:
                    continue
                bands = np.split(bars, np.where(np.diff(bars) > 1)[0] + 1)
                if (
                    len(bands) != 2
                    or bands[1][-1] < h * 0.88
                    or not 0.18 * h < bands[0][0] < 0.64 * h
                ):
                    continue
                if glyph[:, int(0.35 * w) : int(0.65 * w)].mean(0).max() < 0.73:
                    continue
                # Disambiguate a sign misread as a digit using the actual
                # number of whole characters on both sides.
                left_count = sum(
                    1
                    for a, b, c, d, e in labels
                    if a < l and 0.65 * unit < d < 1.28 * unit and c < unit * 1.25
                )
                right_count = sum(
                    1
                    for a, b, c, d, e in labels
                    if a > l and 0.65 * unit < d < 1.28 * unit and c < unit * 1.25
                )
                cleaned = re.sub(r"[^0-9.]", "", guess)
                first, middle, last = cleaned.split(".")
                split = left_count - len(first)
                if not first or split < 1 or len(middle) <= split or right_count < 2:
                    continue
                if right_count != len(last) + 1:
                    # Ignore a triangular flag beyond the numeric string.
                    if right_count + 1 == len(last) + 1 and any(
                        d > 1.3 * unit and a > l for a, b, c, d, e in labels
                    ):
                        last = last[:-1]
                    else:
                        continue
                return first + "." + middle[:split] + "±" + middle[-1] + "." + last
    # Both a central crossbar and a separate lower bar are required.
    match = re.fullmatch(r"(\d+(?:\.\d+)?)?([+£±4])([0-9]\.\d+)", guess)
    if match:
        before, mark, after = match.groups()
        before = before or ""
        if mark == "4" and "." not in before:
            return guess
        anchor = len(before) / len(guess) * width
        for l, t, w, h, n in labels:
            if abs(l - anchor) > height * 0.58 or w < height * 0.4 or w > height * 1.35:
                continue
            g = ink[:, l : l + w]
            bars = np.where(g.mean(axis=1) > 0.77)[0]
            if len(bars) < 2:
                continue
            groups = np.split(bars, np.where(np.diff(bars) > 1)[0] + 1)
            if (
                len(groups) != 2
                or groups[-1][-1] < height * 0.78
                or groups[0][0] < height * 0.12
            ):
                continue
            if g[:, int(w * 0.38) : int(w * 0.62)].sum(axis=0).max() < height * 0.53:
                continue
            return before + "±" + after
    return guess


def ocr(a, psm=6):
    gray = cv.cvtColor(a, cv.COLOR_RGB2GRAY)
    mask = 255 - gray
    for size in [(70, 1), (1, 70)]:
        lines = cv.morphologyEx(
            mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, size)
        )
        gray[cv.dilate(lines, np.ones((3, 3), np.uint8)) > 85] = 255
    r = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", str(psm), "tsv"],
        input=cv.imencode(".png", gray)[1].tobytes(),
        capture_output=True,
        timeout=60,
        check=True,
    )
    out = []
    for line in r.stdout.decode().splitlines()[1:]:
        cols = line.split("\t", 11)
        if len(cols) != 12 or not cols[11].strip() or cols[11] in ("|", ";"):
            continue
        x, y, w, h = map(int, cols[6:10])
        out.append((x, y, x + w, y + h, read_signs(gray, x, y, x + w, y + h, cols[11])))
    return out


def scan(im, region):
    a = np.array(im)
    H, W = a.shape[:2]
    left, top, right, bottom = region
    words = []
    for y in range(0, max(1, H - 250), 2600):
        for x in range(0, max(1, W - 300), 3500):
            tile = a[y : y + 2850, x : x + 3800]
            if tile.size == 0:
                continue

            def run():
                return ocr(tile)

            found = (
                store.cached(
                    "ocr5-"
                    + hashlib.sha256(
                        tile.tobytes() + str(tile.shape).encode()
                    ).hexdigest(),
                    run,
                )
                if (store.ROOT / "review.sqlite").exists()
                else run()
            )
            for u, v, m, n, t in found:
                # Each tile owns the centers up to the midpoint of the overlap.
                # Reject cut-off fragments on either side of an interior edge.
                hx, hy = (u + m) / 2, (v + n) / 2
                if (
                    (x and (hx < 150 or u < 2))
                    or (y and (hy < 125 or v < 2))
                    or (x + 3800 < W and (hx >= 3650 or m > 3798))
                    or (y + 2850 < H and (hy >= 2725 or n > 2848))
                ):
                    continue
                words.append(
                    (
                        left + (x + u) / W * (right - left),
                        top + (y + v) / H * (bottom - top),
                        left + (x + m) / W * (right - left),
                        top + (y + n) / H * (bottom - top),
                        t,
                    )
                )
    return words


def bounds(ws):
    return [
        min(v[0] for v in ws),
        min(v[1] for v in ws),
        max(v[2] for v in ws),
        max(v[3] for v in ws),
    ]


def text(ws):
    return " ".join(w[4] for w in ws)


def lines(ws):
    groups = []
    for word in sorted(ws, key=lambda w: w[1] + w[3]):
        if not groups or abs(sum(word[1:4:2]) - sum(groups[-1][0][1:4:2])) > max(
            0.003, (word[3] - word[1]) * 0.88
        ):
            groups.append([])
        groups[-1].append(word)
    return [sorted(g) for g in groups]


title = re.compile(
    r"^(part\s*(?:number|no\.?|#)|drawing\s*(?:number|no\.?)|revision|rev\.?|material|scale|units?|author|drawn by|date|sheet)(?:\s*[:=]\s*|\s+)(.+)$",
    re.I,
)


def parse(ws, method):
    rows = []

    def emit(k, g, f, flag=False):
        rows.append(
            dict(
                kind=k,
                box=[min(1, max(0, x)) for x in bounds(g)],
                fields=f,
                method=method,
                flag=flag or method == "OCR",
            )
        )

    cols = None
    for g in lines(ws):
        names = [w[4].lower().strip(" .:#") for w in g]

        def col(options):
            return next(
                (
                    i
                    for i, n in enumerate(names)
                    if n.split() and n.split()[0] in options.split()
                ),
                None,
            )

        ii = col("item pos no find")
        nn = col("part name description component")
        qq = col("qty quantity qnty")
        mm = col("material spec specification")
        end = len(g)
        if (
            None not in (ii, nn, mm)
            and ii == 0
            and len({ii, nn, mm, qq}) == 4
            and nn < mm
            and (qq is not None or mm - nn >= 3)
        ):
            if qq is None:
                qq = mm - 1
            ids = sorted([(ii, "item"), (nn, "name"), (qq, "qty"), (mm, "material")])
            cols = [(g[i][0], k) for i, k in ids]
            end = max(mm, qq, nn, ii) + 1
            colmax = g[end][0] - 0.005 if end < len(g) else 1
            g = g[end:]
        elif (
            cols
            and g
            and re.fullmatch(r"\d+(?:\.\d+)*", g[0][4])
            and abs(g[0][0] - cols[0][0]) < 0.04
        ):
            cells = {k: [] for _, k in cols}
            part = [w for w in g if w[0] < colmax]
            for w in part:
                k = next(
                    (k for x, k in reversed(cols) if w[0] >= x - 0.018), cols[0][1]
                )
                cells[k].append(w)
            fields = {k: text(v) for k, v in cells.items()}
            if fields["name"]:
                emit("bom", part, fields, not fields["qty"].isdigit())
                g = g[len(part) :]
        blocks = []
        for w in g:
            if not blocks or w[0] - blocks[-1][-1][2] > 0.027:
                blocks.append([])
            blocks[-1].append(w)
        for block in blocks:
            t = text(block).strip(" |,")
            m = title.match(t)
            if m:
                k = m[1].lower()
                key = next(
                    (
                        v
                        for prefix, v in [
                            ("part", "part"),
                            ("drawing", "drawing"),
                            ("rev", "revision"),
                            ("drawn", "author"),
                            ("unit", "units"),
                        ]
                        if k.startswith(prefix)
                    ),
                    k,
                )
                emit("title", block, {key: m[2]})
            elif re.search(
                r"±|[Ø⌀⌖⊥∥°]|\+\s*[/−-]|\b(?:note|deburr|surface finish|tolerance|weld|remove burrs|chamfer)\b|\d\s*(?:mm|in)\b|^R?(?:\d{2,}|\d+\.\d+)$|\d+\s*[+]\d+\.\d+",
                t,
                re.I,
            ):
                emit("callout", block, {"text": t})
    return rows


def outline_records(image, native, render_again):
    """Recover CAD outlines when a file has almost no selectable text."""
    a = np.array(image)
    h, w = a.shape[:2]
    rows = []

    def add(box, key, value, method="OCR"):
        rows.append(
            dict(
                kind="callout" if key == "text" else "title",
                fields={key: value},
                box=list(box),
                method=method,
                flag=True,
            )
        )

    def read(angle):
        key = (
            "outline-v4:"
            + str(angle)
            + ":"
            + hashlib.sha256(a.tobytes() + str(a.shape).encode()).hexdigest()
        )
        run = lambda: ocr(np.rot90(a, angle), 11)
        return (
            store.cached(key, run) if (store.ROOT / "review.sqlite").exists() else run()
        )

    # A separate dark-ink pass suppresses pale leaders and construction lines.
    horizontal = []
    for angle in [0, 3]:
        for x, y, r, b, t in read(angle):
            box = (
                (x / w, y / h, r / w, b / h)
                if not angle
                else (y / w, 1 - r / h, b / w, 1 - x / h)
            )
            t = t.strip(" |()")
            if not angle:
                horizontal.append((*box, t))
            if re.fullmatch(r"(?:[ØøR]?[0-9]{1,4}\.\d{1,4})(?:±\d+\.\d+)?", t):
                add(box, "text", t)
    if (
        not any(r["kind"] == "callout" for r in rows)
        or len(horizontal) > 0
        and any(w[4].upper() == "TITLE" for w in horizontal)
    ):
        scaled = np.array(render_again())
        scaled[scaled > 100] = 255
        sh, sw = scaled.shape[:2]
        additional = []
        for x, y, r, b, t in ocr(scaled, 11):
            if re.fullmatch(r"\d{1,3}\.\d+|\d{2,3}", t) and 0.06 < y / sh < 0.94:
                additional.append(
                    dict(
                        box=[x / sw, y / sh, r / sw, b / sh],
                        fields={"text": t},
                        method="OCR",
                        kind="callout",
                        flag=True,
                    )
                )
        if len(additional) > len(rows):
            rows = additional
    # Read detached labels and their nearest right-hand value in the border.
    for l, t, r, b, label in horizontal:
        label = label.upper().strip(".: ")
        candidates = sorted(
            (x, y, u, v, s)
            for x, y, u, v, s in horizontal
            if 0 <= x - r < 0.145 and abs(y + v - t - b) < 0.016
        )
        if (
            label.endswith("SHEET")
            and candidates
            and re.fullmatch(r"\d+/\d+", candidates[0][4])
        ):
            add(candidates[0][:4], "sheet", candidates[0][4])
        if (
            t > 0.5
            and label == "DATE"
            and candidates
            and re.fullmatch(r"\d{2}/\d{2}/\d{4}", candidates[0][4])
        ):
            add(candidates[0][:4], "date", candidates[0][4])
        if (
            t > 0.5
            and label == "DRAWN"
            and len(candidates) >= 2
            and all(re.fullmatch("[A-Za-z]+", c[4]) for c in candidates[:2])
        ):
            add(bounds(candidates[:2]), "author", text(candidates[:2]))
        if label.endswith("SHEET") and not any(
            "sheet" in row["fields"] for row in rows
        ):
            strip = a[
                max(0, int(t * h) - 12) : min(h, int(b * h) + 12),
                int(r * w) : min(w, int((r + 0.13) * w)),
            ]
            if strip.size:
                for x, y, u, v, s in ocr(strip, 7):
                    if re.fullmatch(r"\d+/\d+", s):
                        add((r, t, min(1, r + 0.13), b), "sheet", s)
                        break
        if t < 0.78:
            continue
        if label in ("REV", "REVISION", "SCALE") and candidates:
            val = candidates[0][4]
            if label == "SCALE" and re.fullmatch(r"(?i)none|NTS|\d+:\d+", val):
                add(candidates[0][:4], "scale", val)
            elif label.startswith("REV") and re.fullmatch(r"[A-Z0-9]{1,4}", val):
                add(candidates[0][:4], "revision", val)
            elif (
                label.startswith("REV")
                and re.fullmatch(r"[A-Z]l", val)
                and any(
                    s in (val[0] + "1", val[0] + "0", "A0", "AO")
                    for *_, s in horizontal
                )
            ):
                add(candidates[0][:4], "revision", val[0] + "1")
        if label in ("UNIT", "UNITS"):
            for x, y, u, v, s in horizontal:
                if (
                    abs(x - l) < 0.04
                    and abs(t - y) < 0.05
                    and s.lower() in ("mm", "in", "cm")
                ):
                    add((x, y, u, v), "units", s.lower())
                    break
        if label == "DRAWING":
            for x, y, u, v, s in native:
                if (
                    l - 0.02 < x < r + 0.03
                    and b < y < b + 0.1
                    and re.fullmatch("[A-Za-z0-9_-]+", s)
                ):
                    if not any("drawing" in rec["fields"] for rec in rows):
                        add((x, y, u, v), "drawing", s, "Vector")
    return rows


def title_hints(ws, out):
    present = {k for rec in out for k in rec["fields"]}
    for l, t, r, b, word in ws:
        field = None
        units = re.search(r"(?i)dimensions\s+in\s+(mm|cm|inches)\b", word)
        if units:
            field = ("units", units[1].lower())
        elif word in ("mm", "cm", "inches") and any(
            abs(x - l) < 0.04
            and 0 < t - y < 0.04
            and s.lower() in ("dimensions:", "units:")
            for x, y, _, _, s in ws
        ):
            field = ("units", word)
        elif (
            l > 0.55
            and t > 0.78
            and re.fullmatch(r"(?=.*[0-9])(?=.*[A-Z])[0-9A-Z-]{4,}", word)
            and b - t > 0.025
            and sum(w[4] == word for w in ws) > 1
        ):
            field = ("part", word)
        if field and field[0] not in present:
            out.append(
                dict(
                    kind="title",
                    fields={field[0]: field[1]},
                    box=[l, t, r, b],
                    method="Vector",
                    flag=True,
                )
            )
            present.add(field[0])


def grid(im, area, words):
    """Read a cropped four-column table from its ruling, independent of text alignment."""
    left, top, right, bottom = area
    width, height = im.size
    if min(width, height) < 80:
        return []
    ink = np.asarray(im.convert("L")) < 145

    def guides(axis):
        indices = np.where(ink.mean(axis) > 0.65)[0]
        return [
            int(np.mean(g))
            for g in np.split(indices, np.where(np.diff(indices) > 2)[0] + 1)
            if len(g)
        ]

    xs, ys = guides(0), guides(1)
    if len(xs) != 5 or not 4 <= len(ys) <= 150 or min(np.diff(ys)) < 9:
        return []
    table = [[[] for _ in range(4)] for _ in ys[1:]]
    for token in words:
        x, t, u, v, s = token
        ix = int(np.searchsorted(xs, ((x + u) / 2 - left) * width / (right - left))) - 1
        iy = int(np.searchsorted(ys, ((t + v) / 2 - top) * height / (bottom - top))) - 1
        if 0 <= ix < 4 and 0 <= iy < len(table):
            table[iy][ix].append(token)
    matrix = [[text(sorted(cell)).strip() for cell in row] for row in table]
    header = next(
        (
            i
            for i, line in enumerate(matrix[:4])
            if re.search(r"ITEM|POS", line[0], re.I)
            and any("MAT" in s.upper() for s in line)
        ),
        None,
    )
    if header is None:
        return []
    material = next(i for i, s in enumerate(matrix[header]) if "MAT" in s.upper())
    if material not in (2, 3):
        return []
    quantity = 5 - material
    out = []
    for i in range(header + 1, len(matrix)):
        row = matrix[i]
        if not row[1]:
            continue
        fields = {
            "item": row[0],
            "name": row[1],
            "material": row[material],
            "qty": row[quantity],
        }
        for k in ["item", "qty"]:
            token = fields[k]
            if re.fullmatch(r"[lI1L]+", token):
                fields[k] = "1" * len(token)
        box = [
            left + xs[0] / width * (right - left),
            top + ys[i] / height * (bottom - top),
            left + xs[-1] / width * (right - left),
            top + ys[i + 1] / height * (bottom - top),
        ]
        out.append(
            dict(
                kind="bom",
                fields=fields,
                method="Table OCR" if quantity == 3 else "OCR",
                flag=True,
                box=box,
            )
        )
    return out


def read_raster(im, area):
    words = scan(im, area)
    ruled = grid(im, area, words)
    if ruled:
        return ruled
    best = parse(words, "OCR")

    def quality(rows):
        return sum(
            3
            if row["kind"] == "bom"
            else 2
            if row["kind"] == "title"
            else 1
            if "±" in row["fields"]["text"]
            else 0
            for row in rows
        )

    # Sparse or sideways scans can lack usable text in their native orientation.
    if quality(best) >= 4 or min(im.size) < 250 or area != (0, 0, 1, 1):
        return best
    for turns in (1, 3, 2):
        rotated = im.rotate(turns * 90, expand=True)
        candidates = parse(scan(rotated, area), "OCR")
        if quality(candidates) <= quality(best):
            continue
        for row in candidates:
            l, t, r, b = row["box"]
            for _ in range(turns):
                l, t, r, b = 1 - b, l, 1 - t, r
            row["box"] = [l, t, r, b]
        best = candidates
        if quality(best) >= 6:
            break
    return best


def extract(path, page):
    path = Path(path)
    if path.suffix != ".pdf":
        return read_raster(drawing.render(path, 0, 100000), (0, 0, 1, 1))
    with fitz.open(path) as doc:
        p = doc[page]
        w, h = p.rect.width, p.rect.height

        def norm(r):
            b = fitz.Rect(r) * p.rotation_matrix
            return (b.x0 / w, b.y0 / h, b.x1 / w, b.y1 / h)

        # Group native spans before page rotation, in the original table axes.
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
                        ws.append(
                            (x / uw, y / uh, r / uw, b / uh, span["text"].strip())
                        )

        # CAD producers sometimes rotate the text itself and compensate with /Rotate.
        def turn(box, count):
            l, t, r, b = box
            for _ in range(count % 4):
                l, t, r, b = 1 - b, l, 1 - t, r
            return [l, t, r, b]

        orientation = directions.most_common(1)[0][0] if directions else 0
        upright = [(*turn(w[:4], orientation), w[4]) for w in ws]
        out = parse(upright, "Vector")
        title_hints(upright, out)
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
            # Sparse CAD exports can still contain native title fields.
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
        for area in set(areas):
            l, t, r, b = area
            area = (max(0, l), max(0, t), min(1, r), min(1, b))
            l, t, r, b = area
            if r <= l or b <= t or (r - l) * (b - t) < 0.002:
                continue
            im = drawing.render(path, page, min(5500, max(3100, int(w * 4.17))), area)
            out += read_raster(im, area)
        return out


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]))))
