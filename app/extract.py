import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
import pymupdf as fitz

from . import drawing, store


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
        out.append((x, y, x + w, y + h, cols[11]))
    return out


def scan(im, region):
    a = np.array(im)
    H, W = a.shape[:2]
    left, top, right, bottom = region
    words = []
    for y in range(0, H, 2600):
        for x in range(0, W, 3500):
            tile = a[y : y + 2850, x : x + 3800]
            if tile.size == 0:
                continue

            def run():
                return ocr(tile)

            found = (
                store.cached(
                    "ocr3-"
                    + hashlib.sha256(
                        tile.tobytes() + str(tile.shape).encode()
                    ).hexdigest(),
                    run,
                )
                if (store.ROOT / "review.sqlite").exists()
                else run()
            )
            for u, v, m, n, t in found:
                if (x and m < 260) or (y and n < 210):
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
    r"^(part\s*(?:number|no\.?|#)|drawing\s*(?:number|no\.?)|revision|rev\.?|material|scale|units?|author|drawn by|date|sheet)\s*[:=]?\s+(.+)$",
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
        raw = text(g)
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
            and ii < nn < mm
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
                r"±|[Ø⌀⌖⊥∥°]|\+\s*[/−-]|\b(?:note|deburr|finish|tolerance|weld|remove burrs|chamfer)\b|\d\s*(?:mm|in)\b|^R?\d{2,}(?:\.\d+)?$|\d+\s*[+]\d+\.\d+",
                t,
                re.I,
            ):
                emit("callout", block, {"text": t})
    return rows


def extract(path, page):
    path = Path(path)
    if path.suffix != ".pdf":
        return parse(scan(drawing.render(path, 0, 100000), (0, 0, 1, 1)), "OCR")
    with fitz.open(path) as doc:
        p = doc[page]
        w, h = p.rect.width, p.rect.height

        def norm(r):
            b = fitz.Rect(r) * p.rotation_matrix
            return (b.x0 / w, b.y0 / h, b.x1 / w, b.y1 / h)

        ws = []
        for block in p.get_text("dict", flags=0)["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if span["text"].strip():
                        ws.append((*norm(span["bbox"]), span["text"].strip()))
        out = parse(ws, "Vector")
        areas = [norm(a["bbox"]) for a in p.get_image_info()] if ws else [(0, 0, 1, 1)]
        for area in set(areas):
            l, t, r, b = area
            area = (max(0, l), max(0, t), min(1, r), min(1, b))
            if (r - l) * (b - t) < 0.002:
                continue
            im = drawing.render(path, page, min(5500, int(w * 4.17)), area)
            out += parse(scan(im, area), "OCR")
        return out


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]))))
