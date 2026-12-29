import hashlib
import itertools
import os
import re
import subprocess
from collections import Counter

import cv2 as cv
import numpy as np
from PIL import Image

from . import gdt, store
from .ocr import SKEW, Doubt, bounds, kept, lines, ocr, scan, tess, text
from .parser import classify, field, header, parse
from .parser import label as title_label


def outline_records(image, native, render_again):
    """Recover CAD outlines when a file has almost no selectable text."""
    a = np.array(image)
    h, w = a.shape[:2]
    rows = []

    def add(box, key, value, method="OCR"):
        rows.append(
            {
                "kind": "callout" if key == "text" else "title",
                "fields": {key: value},
                "box": list(box),
                "method": method,
                "flag": True,
            }
        )

    def read(angle):
        key = (
            "outline-v5:"
            + str(angle)
            + ":"
            + hashlib.sha256(a.tobytes() + str(a.shape).encode()).hexdigest()
        )
        run = lambda: ocr(np.rot90(a, angle), 11)
        return store.cached(key, run) if os.getenv("FOLIO_OCR_CACHE") == "1" else run()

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
                    {
                        "box": [x / sw, y / sh, r / sw, b / sh],
                        "fields": {"text": t},
                        "method": "OCR",
                        "kind": "callout",
                        "flag": True,
                    }
                )
        if len(additional) > len(rows):
            rows = additional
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
                ) and not any("drawing" in rec["fields"] for rec in rows):
                    add((x, y, u, v), "drawing", s, "Vector")
    return rows


def resolve_digits(items, observations, confirmed=None):
    """Only correct a suspect item when its ink and two independent neighbours agree."""
    result = list(items)
    confirmed = confirmed or {}
    for i, (raw, seen) in enumerate(zip(items, observations, strict=True)):
        if (
            "." in raw
            or raw.startswith("0")
            or (raw.isdigit() and items.count(raw) == 1 and i not in confirmed)
            or (re.search(r"\d[A-Z]", raw) and i not in confirmed)
        ):
            continue
        neighbours = [
            int(items[j]) + i - j
            for j in range(max(0, i - 3), min(len(items), i + 4))
            if i != j and re.fullmatch("[1-9][0-9]{0,6}", items[j])
        ]
        choices = [
            str(v) for v, n in Counter(neighbours).items() if n >= 2 and str(v) in seen
        ]
        if (
            len(choices) == 1
            and raw not in seen
            and confirmed.get(i, choices[0]) == choices[0]
        ):
            result[i] = choices[0]
    return result


def numeric_cells(im, xs, ys, qty, rows):
    """Re-read small numeric cells without adjacent names and ruling lines."""
    if (
        len(rows) < 3
        or min(np.diff(ys)) < 12
        or min(np.diff(xs)) <= 10
        or not 22 <= np.median(np.diff(ys)) <= 75
    ):
        return
    if not any(not r[0].isdigit() or not r[qty].isdigit() for r in rows):
        return
    gray = np.asarray(im.convert("L"))
    stride = int(np.median(np.diff(ys))) + 20
    if max(np.diff(ys)) > stride or max(xs[j + 1] - xs[j] for j in (0, qty)) > 220:
        return
    split = max(120, xs[1] - xs[0] + 30)
    strip = np.full((len(rows) * stride, split + 280), 255, dtype=np.uint8)
    for i, (top, bottom) in enumerate(itertools.pairwise(ys)):
        for col, x in [(0, 30), (qty, 30 + split)]:
            cell = gray[top + 4 : bottom - 4, xs[col] + 5 : xs[col + 1] - 5]
            start = i * stride + min(14, stride - len(cell))
            strip[start : start + len(cell), x : x + cell.shape[1]] = cell
    seen = [set() for _ in rows]
    votes = [Counter() for _ in rows]
    for scale, binary in [(1, False), (1.6, False), (2, False), (1.6, True)]:
        source = cv.threshold(strip, 140, 255, cv.THRESH_BINARY)[1] if binary else strip
        enlarged = cv.resize(
            source, None, fx=scale, fy=scale, interpolation=cv.INTER_CUBIC
        )
        result = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                "6",
                "-c",
                "tessedit_char_whitelist=0123456789. ",
                "tsv",
            ],
            input=cv.imencode(".png", enlarged)[1].tobytes(),
            capture_output=True,
            timeout=15,
            check=True,
        )
        for line in result.stdout.decode().splitlines()[1:]:
            parts = line.split("\t", 11)
            if len(parts) != 12 or not parts[11].isdigit():
                continue
            x, y, w, h = map(int, parts[6:10])
            i = int((y + h / 2) / scale / stride)
            if i >= len(rows):
                continue
            if (x + w / 2) / scale < split + 10:
                seen[i].add(parts[11])
            else:
                votes[i][parts[11]] += 1
    items = [r[0] for r in rows]
    probes = 0
    confirmed = {}
    for i, token in enumerate(items):
        ambiguous = items.count(token) > 1 and token in seen[i] and len(seen[i]) > 1
        valid = token.isdigit() or re.search(r"\d[A-Z]", token)
        suspect = valid and seen[i] and token not in seen[i]
        if probes >= 8 or not (ambiguous or suspect):
            continue
        cell = gray[ys[i] + 4 : ys[i + 1] - 4, xs[0] + 5 : xs[1] - 5]
        x, y, w, h = cv.boundingRect((cell < 120).astype("uint8"))
        if not w or not h:
            continue
        probes += 1
        patch = np.pad(cell[y : y + h, x : x + w], 5, constant_values=255)
        if suspect:
            patch = cv.resize(patch, None, fx=2, fy=2, interpolation=cv.INTER_CUBIC)
        single = (
            subprocess.run(
                [
                    "tesseract",
                    "stdin",
                    "stdout",
                    "--psm",
                    "7",
                    "-c",
                    "tessedit_char_whitelist=0123456789",
                ],
                input=cv.imencode(".png", patch)[1].tobytes(),
                capture_output=True,
                timeout=8,
                check=True,
            )
            .stdout.decode()
            .strip()
        )
        if single in seen[i]:
            seen[i] = {single}
            confirmed[i] = single
    resolved = resolve_digits(items, seen, confirmed)
    for i, row in enumerate(rows):
        row[0] = resolved[i]
        if re.fullmatch(r"[^0-9.]*", row[qty]) and len(votes[i]) == 1:
            digit, n = votes[i].most_common(1)[0]
            if n >= 2:
                row[qty] = digit


def grid(im, area, words):
    """Read a cropped table from its ruling, independent of text alignment."""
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
    if not 5 <= len(xs) <= 9 or not 4 <= len(ys) <= 150 or min(np.diff(ys)) < 9:
        return []
    table = [[[] for _ in xs[1:]] for _ in ys[1:]]
    for token in words:
        x, t, u, v, _s = token
        ix = int(np.searchsorted(xs, ((x + u) / 2 - left) * width / (right - left))) - 1
        iy = int(np.searchsorted(ys, ((t + v) / 2 - top) * height / (bottom - top))) - 1
        if 0 <= ix < len(xs) - 1 and 0 <= iy < len(table):
            table[iy][ix].append(token)
    matrix = [
        [str(text([w for line in lines(cell) for w in line])).strip() for cell in row]
        for row in table
    ]
    first = next(
        (
            i
            for i, line in enumerate(matrix[:4])
            if re.search(r"ITEM|POS", line[0], re.IGNORECASE)
            and any("MAT" in s.upper() for s in line)
        ),
        None,
    )
    if first is None:
        return []
    material = next(i for i, s in enumerate(matrix[first]) if "MAT" in s.upper())
    name, number = 1, None
    if len(xs) == 5:
        if material not in (2, 3):
            return []
        quantity = 5 - material
    else:
        head = header(
            [(x, 0, x, 0, s) for x, s in zip(xs, matrix[first], strict=False)]
        )
        if not head:
            return []
        at = {k: xs.index(x) for x, k in head[0]}
        name, quantity, material, number = (
            at["name"],
            at["qty"],
            at["material"],
            at.get("part_number"),
        )
    read = [list(row) for row in matrix]
    try:
        numeric_cells(im, xs, ys[first + 1 :], quantity, matrix[first + 1 :])
    except (subprocess.SubprocessError, OSError):
        pass
    out = []
    for i in range(first + 1, len(matrix)):
        row = matrix[i]
        if not row[name]:
            continue
        fields = {
            "item": row[0],
            "name": row[name],
            "material": re.sub(r"^\$(?=\d{3}\b)", "S", row[material]),
            "qty": row[quantity],
        }
        for k in ["item", "qty"]:
            token = fields[k]
            if re.fullmatch(r"[lI1L]+", token):
                fields[k] = "1" * len(token)
        repaired = [fields[k] for k in ("item", "name", "material", "qty")] != [
            read[i][j] for j in (0, name, material, quantity)
        ]
        box = [
            left + xs[0] / width * (right - left),
            top + ys[i] / height * (bottom - top),
            left + xs[-1] / width * (right - left),
            top + ys[i + 1] / height * (bottom - top),
        ]
        out.append(
            {
                "kind": "bom",
                "fields": fields,
                "method": "Table OCR" if quantity == 3 else "OCR",
                "flag": repaired
                or not fields["qty"].isdigit()
                or any(isinstance(w[4], Doubt) for cell in table[i] for w in cell),
                "box": box,
            }
        )
        if number is not None:
            out[-1]["extra"] = {"part_number": row[number]}
    return out


def ruling(gray, length):
    """Masks of the horizontal and the vertical ruled lines at least this long."""
    ink = (gray < 145).astype("uint8")
    return [
        cv.morphologyEx(ink, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, s))
        for s in [(length, 1), (1, length)]
    ]


def spot(area, size, box):
    left, top, right, bottom = area
    return [
        float(edge + v / n * span)
        for edge, v, n, span in zip(
            (left, top, left, top),
            box,
            size * 2,
            (right - left, bottom - top) * 2,
            strict=True,
        )
    ]


def within(words, box):
    return [
        w
        for w in words
        if box[0] < (w[0] + w[2]) / 2 < box[2] and box[1] < (w[1] + w[3]) / 2 < box[3]
    ]


def tables(im, area, words):
    """Ruled parts lists inside a larger scan, each read from its own ruling, and the words left."""
    out = []
    for x, y, w, h, _ in cv.connectedComponentsWithStats(
        np.bitwise_or(*ruling(np.asarray(im.convert("L")), 70))
    )[2][1:]:
        if w < 200 or h < 80:
            continue
        box = spot(area, im.size, (x, y, x + w, y + h))
        inside = within(words, box)
        found = grid(im.crop((x, y, x + w, y + h)), box, inside)
        if found:
            out += found
            words = [v for v in words if v not in inside]
    return out, words


def inked(mask, boxes, height=48):
    """The strokes in these boxes on clean white paper, scaled to one text height."""
    x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
    r, d = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    paper = np.full((d - y, r - x), 255, "uint8")
    for u, v, w, h in boxes:
        part = mask[v : v + h, u : u + w]
        paper[v - y : v - y + h, u - x : u - x + w][part] = 0
    size = (max(1, round((r - x) * height / (d - y))), height)
    paper = cv.resize(paper, size, interpolation=cv.INTER_CUBIC)
    return cv.copyMakeBorder(paper, 24, 24, 24, 24, cv.BORDER_CONSTANT, value=255)


def spelled(mask, boxes, letters):
    """One character for each stroke group, retried with bolder and smaller strokes."""
    for height, bold in ((48, 0), (48, 5), (32, 3), (40, 0)):
        paper = inked(mask, boxes, height)
        if bold:
            paper = cv.erode(
                paper, cv.getStructuringElement(cv.MORPH_ELLIPSE, (bold, bold))
            )
        for psm in (7, 8) if len(boxes) > 1 else (10, 8):
            t = tess(paper, psm, letters)
            if len(t) == len(boxes):
                return t
    if len(boxes) == 1:
        return None
    each = ""
    for b in boxes:
        t = spelled(mask, [b], letters)
        if not t:
            return None
        each += t
    return each


def slashed(part):
    """A circle cut by a slash has two openings that differ in height and in side."""
    holes = cv.connectedComponentsWithStats(
        np.pad(~part, 1, constant_values=True).astype("uint8"), connectivity=4
    )
    large = [
        c
        for s, c in zip(holes[2][2:], holes[3][2:], strict=True)
        if s[4] > 0.04 * part.size
    ]
    return len(large) == 2 and abs(large[0][0] - large[1][0]) > 0.12 * part.shape[1]


CIRCLED = dict(zip("MLPFSTU", "ⓂⓁⓅⒻⓈⓉⓊ", strict=True))


def framed(gray, cell, datum=False):
    """Text of one cell of a tolerance frame, or None when a stroke stays unread."""
    mask, boxes = gdt.marks(gray, cell)
    out, plain = [], []
    rings = [
        a
        for a in boxes
        if a[3] > 0.35 * cell[3]
        and any(
            a[0] < b[0]
            and a[1] < b[1]
            and a[0] + a[2] > b[0] + b[2]
            and a[1] + a[3] > b[1] + b[3]
            and b[3] > 0.3 * a[3]
            for b in boxes
        )
    ]
    for ring in rings:
        inside = [
            b
            for b in boxes
            if b != ring
            and ring[0] < b[0] + b[2] / 2 < ring[0] + ring[2]
            and ring[1] < b[1] + b[3] / 2 < ring[1] + ring[3]
        ]
        letter = len(inside) == 1 and spelled(mask, inside, "MLPFSTU")
        if not letter:
            return None
        out.append((ring[0], CIRCLED[letter]))
        boxes = [b for b in boxes if b != ring and b not in inside]
    tall = max((b[3] for b in boxes), default=0)
    if not tall:
        return None
    for b in boxes:
        x, y, w, h = b
        if max(w, h) < 0.4 * tall:
            out.append((x, "." if y + h / 2 > 0.5 * cell[3] else "'"))
        elif not datum and slashed(mask[y : y + h, x : x + w]):
            out.append((x, "Ø"))
        else:
            plain.append(b)
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ-" if datum else "0123456789"
    if plain:
        whole = spelled(mask, plain, letters)
        if not whole:
            return None
        out += [(b[0], c) for b, c in zip(plain, whole, strict=True)]
    return "".join(c for _, c in sorted(out))


def frames(im, area, words, fine=None):
    """Feature control frames on a scan, and the words left.

    The symbol is named by shape, because English OCR data has none of them. Every
    frame is flagged, and a symbol that fits no shape clearly is left as a question mark.
    """
    out = []
    if fine:
        W, H, crop = fine
        for y in range(0, max(1, H - 250), 2200):
            for x in range(0, max(1, W - 300), 3000):
                r, b = min(W, x + 3800), min(H, y + 2850)
                tile = Image.fromarray(np.asarray(crop(x, y, r, b)))
                for row in frames(tile, spot(area, (W, H), (x, y, r, b)), [])[0]:
                    same = [v for v in out if within([row["box"]], v["box"])]
                    same += [v for v in out if within([v["box"]], row["box"])]
                    if any(
                        v["box"][2] - v["box"][0] >= row["box"][2] - row["box"][0]
                        for v in same
                    ):
                        continue
                    out = [v for v in out if v not in same] + [row]
    else:
        gray = np.asarray(im.convert("L"))
        for cells in gdt.runs(gray):
            name = gdt.symbol(gdt.marks(gray, cells[0])[0])
            strokes = gdt.marks(gray, cells[1])[1]
            tall = max((b[3] for b in strokes), default=0)
            point = any(max(b[2:]) < 0.4 * tall for b in strokes)
            if len(strokes) > 14 or not (point or name and name != "○"):
                continue
            try:
                value = framed(gray, cells[1])
                sized = value and re.fullmatch(
                    r"S?Ø?(\d*\.\d+|\d+)[ⓂⓁⓅⒻⓈⓉⓊ]?(?:\d*\.\d+)?[ⓂⓁⓅⒻⓈⓉⓊ]?", value
                )
                if name:
                    if not sized and name not in "⌖⌓⌭⌰◎⏥":
                        continue
                    if name == "○" and "." not in value:
                        continue
                else:
                    mask, boxes = gdt.marks(gray, cells[0])
                    if not (sized and "." in value and boxes):
                        continue
                    if len(boxes) == 1 and boxes[0][3] > 3 * boxes[0][2]:
                        continue
                    if re.search(r"[A-Za-z0-9]", tess(inked(mask, boxes), 7)):
                        continue
                datums = [framed(gray, c, True) or "?" for c in cells[2:]]
            except (subprocess.SubprocessError, OSError):
                continue
            x, y = cells[0][:2]
            box = spot(
                area,
                im.size,
                (x, y, sum(cells[-1][::2]), max(c[1] + c[3] for c in cells)),
            )
            out.append(
                {
                    "kind": "callout",
                    "box": box,
                    "fields": {
                        "text": " ".join(
                            [name or "?", value if sized else "?", *datums]
                        )
                    },
                    "method": "OCR",
                    "flag": True,
                    "detail": classify("")
                    | {
                        "type": "gdt",
                        "symbol": name,
                        "nominal": float(sized[1]) if sized else None,
                    },
                }
            )
    for row in out:
        inside = within(words, row["box"])
        words = [v for v in words if v not in inside]
    return out, words


RASTER_BALLOONS = True


def balloons(im, area):
    """Item balloons on a scan: a small clean circle around one to three digits."""
    gray = np.asarray(im.convert("L"))
    width = gray.shape[1]
    labels, stats = cv.connectedComponentsWithStats(
        (gray >= 145).astype("uint8"), connectivity=4
    )[1:3]

    out = []
    for i, (x, y, w, h, n) in enumerate(stats):
        if not (i and 0.012 * width < w < 0.06 * width and abs(w - h) < 0.12 * w):
            continue
        disc = (labels[y : y + h, x : x + w] == i).astype("uint8")
        edge = max(
            cv.findContours(disc, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0],
            key=cv.contourArea,
        )
        full = cv.contourArea(edge)
        if (
            4 * np.pi * full < 0.85 * cv.arcLength(edge, True) ** 2
            or not 0.004 < 1 - n / full < 0.45
        ):
            continue
        glyph = gray[y : y + h, x : x + w].copy()
        inner = cv.drawContours(np.zeros_like(disc), [edge], -1, 1, -1)
        trim = max(3, h // 10)
        inner = cv.erode(
            cv.copyMakeBorder(inner, 1, 1, 1, 1, cv.BORDER_CONSTANT),
            cv.getStructuringElement(cv.MORPH_ELLIPSE, (trim, trim)),
        )[1:-1, 1:-1]
        glyph[inner == 0] = 255
        glyph = cv.resize(
            glyph, None, fx=120 / h, fy=120 / h, interpolation=cv.INTER_CUBIC
        )
        glyph = cv.copyMakeBorder(glyph, 30, 30, 30, 30, cv.BORDER_CONSTANT, value=255)
        try:
            digits, plain = tess(glyph, 10, "0123456789"), tess(glyph, 10)
        except (subprocess.SubprocessError, OSError):
            continue
        if re.fullmatch(r"\d{1,3}", digits) and not re.search(
            r"[A-HJ-NP-RT-Za-km-z]", plain
        ):
            out.append(
                {
                    "kind": "callout",
                    "box": spot(area, im.size, (x, y, x + w, y + h)),
                    "fields": {"text": digits},
                    "method": "OCR",
                    "flag": plain != digits,
                    "detail": classify(digits) | {"type": "balloon"},
                }
            )
    return out


def reread(im, area, words):
    """Tesseract squeezes two short lines beside a taller one into a single tall word.

    Such a word is read again on its own: stacked limits, or a cell that wraps.
    """
    if len(words) < 4:
        return words
    tall = 1.4 * float(np.median([w[3] - w[1] for w in words]))
    a = np.array(im)
    sx, sy = (area[2] - area[0]) / a.shape[1], (area[3] - area[1]) / a.shape[0]
    out, tries = [], 0
    for w in words:
        x, y, r, b = (
            int((w[0] - area[0]) / sx),
            int((w[1] - area[1]) / sy),
            int((w[2] - area[0]) / sx),
            int((w[3] - area[1]) / sy),
        )
        pad = (b - y) // 2
        x, y = max(0, x - pad), max(0, y - 3)
        found = []
        if w[3] - w[1] > tall and tries < 8 and b - y < 200:
            tries += 1
            crop = cv.resize(
                a[y : b + 3, x : r + pad],
                None,
                fx=2,
                fy=2,
                interpolation=cv.INTER_CUBIC,
            )
            try:
                found = kept("reread1-", crop, lambda crop=crop: ocr(crop, 6))
            except (subprocess.SubprocessError, OSError):
                pass
        if len(lines(found)) < 2:
            out.append(w)
            continue
        out += [
            (
                *spot(
                    area, a.shape[1::-1], (x + u / 2, y + v / 2, x + m / 2, y + n / 2)
                ),
                Doubt(t),
            )
            for u, v, m, n, t in found
            if x + (u + m) / 4 > (w[0] - area[0]) / sx
        ]
    return out


def skew(im):
    """Degrees to turn a scan counter-clockwise so its text and ruled lines run level; 0 when level or unclear."""
    gray = np.asarray(im.convert("L"))
    k = min(1, 1000 / max(gray.shape))
    ink = (cv.resize(gray, None, fx=k, fy=k, interpolation=cv.INTER_AREA) < 200) * 1.0
    h, w = ink.shape

    def sharp(angle):
        turned = cv.warpAffine(
            ink, cv.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h)
        )
        return float((turned.sum(0) ** 2).sum() + (turned.sum(1) ** 2).sum())

    best = max(np.arange(-10, 10.5, 0.5), key=sharp)
    best = max(np.arange(best - 0.4, best + 0.5, 0.1), key=sharp)
    return float(best) if abs(best) >= 0.3 and sharp(best) > SKEW * sharp(0) else 0


def original(box, turns):
    l, t, r, b = box
    for _ in range(turns):
        l, t, r, b = 1 - b, l, 1 - t, r
    return [l, t, r, b]


def spun(fine, turns):
    """The full-size tile reader for the sheet after quarter turns."""
    if not fine or not turns:
        return fine
    W, H, crop = fine
    w, h = (H, W) if turns % 2 else (W, H)

    def turned(x0, y0, x1, y1):
        l, t, r, b = original((x0 / w, y0 / h, x1 / w, y1 / h), turns)
        tile = crop(*(round(v) for v in (l * W, t * H, r * W, b * H)))
        return np.ascontiguousarray(np.rot90(tile, turns))

    return w, h, turned


def facing(im, fine):
    """Quarter turns that set a large sheet upright: confident words on its busiest tiles."""
    W, H, crop = fine
    side = min(2000, W, H)
    across, down = max(1, round(W / side)), max(1, round(H / side))
    ink = (np.asarray(im.convert("L")) < 128).astype(np.float32)
    busy = cv.resize(ink, (across, down), interpolation=cv.INTER_AREA).ravel()
    counts = [0] * 4
    for n in busy.argsort()[::-1][:3]:
        x = int((W - side) * (n % across) / max(1, across - 1))
        y = int((H - side) * (n // across) / max(1, down - 1))
        tile = crop(x, y, x + side, y + side)
        for turns in range(4):
            words = ocr(np.ascontiguousarray(np.rot90(tile, turns)), 6)
            counts[turns] += sum(
                type(w[4]) is str and bool(re.fullmatch(r"[A-Za-z]{4,}", w[4]))
                for w in words
            )
    best = counts.index(max(counts))
    return best if counts[best] > 1 + 2 * counts[0] else 0


def missed_titles(im, area, words, rows):
    gray = np.asarray(im.convert("L"))
    H, W = gray.shape
    known = {k for r in rows if r["kind"] == "title" for k in r["fields"]}
    sample = {
        "revision": "A",
        "units": "mm",
        "scale": "1:1",
        "sheet": "1",
        "date": "1 jan 2000",
    }
    out = []
    for l, t, r, b, name in words:
        named = title_label.match(name)
        if not named:
            continue
        name = named[1]
        probe = next((k for k, v in sample.items() if field(name, v, True) == k), None)
        if not probe or probe in known:
            continue
        x0, y1 = (
            int((l - area[0]) / (area[2] - area[0]) * W),
            int((b - area[1]) / (area[3] - area[1]) * H),
        )
        tall = max(8, int((b - t) / (area[3] - area[1]) * H))
        x0, y0 = max(0, x0 - tall // 4), y1 + max(2, tall // 4)
        cell = gray[y0 : y0 + 5 * tall, x0 : x0 + 14 * tall]
        if min(cell.shape) < 12:
            continue
        side = np.flatnonzero((cell < 145).mean(0) > 0.9)
        side = side[side > tall]
        cell = cell[:, : side[0] - 2] if len(side) else cell
        base = np.flatnonzero((cell < 145).mean(1) > 0.9)
        cell = cell[: base[0] - 2] if len(base) else cell
        ys, xs = np.where(cell < 145)
        if min(cell.shape) < 12 or len(ys) < 12:
            continue
        top, left = int(ys.min()), int(xs.min())
        ink = cell[top : ys.max() + 1, left : xs.max() + 1]
        if ink.shape[0] < 0.6 * tall or ink.shape[0] > 4 * tall:
            continue
        k = 48 / ink.shape[0]
        big = cv.resize(ink, None, fx=k, fy=k, interpolation=cv.INTER_CUBIC)
        big = cv.copyMakeBorder(big, 24, 24, 24, 24, cv.BORDER_CONSTANT, value=255)
        alone = big.shape[1] < 2 * big.shape[0]
        try:
            capitals = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-"
            letters = capitals if probe == "revision" else None
            read = [tess(big, psm, letters) for psm in ((10, 8) if alone else (7, 8))]
        except (subprocess.SubprocessError, OSError):
            continue
        if read[0] != read[1] or field(name, read[0], True) != probe:
            continue
        x, y = x0 + left, y0 + top
        box = spot(area, (W, H), (x, y, x + ink.shape[1], y + ink.shape[0]))
        known.add(probe)
        out.append(
            {
                "kind": "title",
                "fields": {probe: read[0]},
                "box": box,
                "method": "OCR",
                "flag": True,
            }
        )
    return out


def read_raster(im, area, fine=None, level=False):
    turns = facing(im, fine) if fine and not level and area == (0, 0, 1, 1) else 0
    if turns:
        rows = read_raster(
            im.rotate(turns * 90, expand=True), area, spun(fine, turns), level=True
        )
        for row in rows:
            row["box"] = original(row["box"], turns)
        return rows
    angle = (
        0 if level or fine or area != (0, 0, 1, 1) or min(im.size) < 250 else skew(im)
    )
    if angle:
        flat = im.rotate(angle, expand=True, fillcolor="white", resample=0)
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        rows = read_raster(flat, area, level=True)
        for row in rows:
            l, t, r, b = row["box"]
            xs, ys = zip(
                *(
                    (
                        (dx * c - dy * s) / im.width + 0.5,
                        (dx * s + dy * c) / im.height + 0.5,
                    )
                    for dx, dy in (
                        ((x - 0.5) * flat.width, (y - 0.5) * flat.height)
                        for x in (l, r)
                        for y in (t, b)
                    )
                ),
                strict=True,
            )
            row["box"] = [
                float(min(1, max(0, v))) for v in (min(xs), min(ys), max(xs), max(ys))
            ]
        return rows
    words = scan(im, area, fine=fine)
    ruled = grid(im, area, words)
    if ruled:
        return ruled
    if not fine:
        words = reread(im, area, words)
    best, words = tables(im, area, words)
    found, words = frames(im, area, words, fine)
    best += found + (balloons(im, area) if RASTER_BALLOONS else [])
    best += parse(words, "OCR")
    if not fine:
        best += missed_titles(im, area, words, best)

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

    if min(im.size) < 250 or area != (0, 0, 1, 1) or level == "turned":
        return best

    angle = 0
    if quality(best) < 4:
        for turns in (1, 3, 2):
            rotated = im.rotate(turns * 90, expand=True)
            candidates, words = tables(rotated, area, scan(rotated, area))
            candidates += parse(words, "OCR")
            if quality(candidates) > quality(best):
                angle = turns
                best = candidates
                for row in best:
                    row["box"] = original(row["box"], angle)
            if quality(best) >= 6:
                break
        if angle:
            rotated = im.rotate(angle * 90, expand=True)
            found = frames(rotated, area, [], spun(fine, angle))[0]
            for row in found + balloons(rotated, area):
                row["box"] = original(row["box"], angle)
                best = [
                    v
                    for v in best
                    if v["kind"] != "callout" or not within([v["box"]], row["box"])
                ] + [row]
    if quality(best) >= 4:
        turns = (angle - 1) % 4
        sideways = im.rotate(turns * 90, expand=True)
        for row in parse(scan(sideways, area, psm=11, fine=spun(fine, turns)), "OCR"):
            l, t, r, b = row["box"]
            word = row["fields"].get("text", "")
            if row["kind"] != "callout" or not re.fullmatch(
                r"[Ø⌀R]?(?:\d{2,4}|\d{1,4}\.\d+)(?:\s?±\s?\d+\.\d+)?", word
            ):
                continue
            if (r - l) * sideways.width <= (b - t) * sideways.height:
                continue
            box = original((l, t, r, b), turns)
            x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if any(
                v[0] <= x <= v[2] and v[1] <= y <= v[3]
                for v in (row["box"] for row in best)
            ):
                continue
            best[:] = [
                v
                for v in best
                if not (
                    v["kind"] == "callout"
                    and v["fields"]["text"] in word
                    and box[0] <= (v["box"][0] + v["box"][2]) / 2 <= box[2]
                    and box[1] <= (v["box"][1] + v["box"][3]) / 2 <= box[3]
                )
            ]
            best.append(
                {
                    "kind": "callout",
                    "box": box,
                    "fields": {"text": word},
                    "method": "OCR",
                    "flag": True,
                }
            )
    return best
